"""Early warning: a week after the offer, will this silent customer ever reply?

Follows docs/evaluation_plan.md. `inputs_at` may use only events up to the moment of prediction.

Three fields sit on the "offer created" event but were filled in later: CreditScore, Accepted and
Selected. A cut-off by time does not catch that, so they are never used as inputs.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
from sklearn.compose import make_column_transformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from .analyse import save

WAIT_DAYS = 7
PERIODS = {
    "learn": (date(2016, 1, 1), date(2016, 8, 1)),
    "choose": (date(2016, 9, 15), date(2016, 11, 1)),
    "final": (date(2016, 11, 1), date(2016, 12, 18)),
}
GROUPS = ["loan_goal", "application_type"]
NUMBERS = [
    "amount", "online", "days_to_offer", "offers_so_far", "offered_share", "monthly_cost", "terms",
    "calls_so_far", "days_since_contact", "weekday",
]  # fmt: skip
FILLED_IN_LATER = {"credit_score", "accepted", "selected"}
# From simplest to most complex, which matters when two are about equally good.
METHODS = ["plain rate", "rate by group", "logistic regression", "boosted trees"]

INPUTS = f"""
WITH silent AS (
  SELECT s.case_id, s.ts AS sent, s.ts + INTERVAL {WAIT_DAYS} DAY AS moment, s.next_ts, s.next_status
  FROM steps s WHERE s.status = 'Offer sent'
    AND (s.next_ts IS NULL OR s.next_ts > s.ts + INTERVAL {WAIT_DAYS} DAY)
), known AS (
  SELECT silent.case_id, e.* EXCLUDE (case_id) FROM silent JOIN events e
    ON e.case_id = silent.case_id AND e.ts <= silent.moment
), summary AS (
  SELECT case_id, min(ts) AS started,
    count(*) FILTER (WHERE activity = 'O_Created') AS offers_so_far,
    arg_max(offered_amount, position) FILTER (WHERE offered_amount IS NOT NULL) AS offered,
    arg_max(monthly_cost, position) FILTER (WHERE monthly_cost IS NOT NULL) AS monthly_cost,
    arg_max(terms, position) FILTER (WHERE terms IS NOT NULL) AS terms,
    count(*) FILTER (WHERE activity = 'W_Call after offers' AND transition = 'resume') AS calls_so_far,
    max(ts) FILTER (WHERE activity LIKE 'W%' AND transition IN ('start', 'resume')) AS last_contact,
    bool_or(activity = 'A_Submitted') AS online
  FROM known GROUP BY case_id
)
SELECT silent.case_id, silent.moment, c.loan_goal, c.application_type,
  c.requested_amount AS amount, s.online::INT AS online,
  date_diff('second', s.started, silent.sent) / 86400.0 AS days_to_offer, s.offers_so_far,
  coalesce(s.offered / nullif(c.requested_amount, 0), 1) AS offered_share,
  coalesce(s.monthly_cost, 0) AS monthly_cost, coalesce(s.terms, 0) AS terms,
  s.calls_so_far, date_diff('second', s.last_contact, silent.moment) / 86400.0 AS days_since_contact,
  isodow(silent.moment) AS weekday
FROM silent JOIN summary s USING (case_id) JOIN cases c USING (case_id)
ORDER BY silent.moment, silent.case_id
"""


def inputs_at(db) -> dict[str, np.ndarray]:
    return dict(db.execute(INPUTS).fetchnumpy())


def outcomes(db) -> dict[str, bool]:
    """True when cancelled. Applications the log leaves unfinished are absent."""
    return dict(
        db.execute(
            "SELECT case_id, next_status = 'Cancelled' FROM steps "
            "WHERE status = 'Offer sent' AND next_status IS NOT NULL"
        ).fetchall()
    )


def matrix(data: dict[str, np.ndarray], rows: np.ndarray) -> np.ndarray:
    columns = [np.asarray(data[n])[rows] for n in GROUPS] + [
        np.asarray(np.ma.filled(data[n], 0), float)[rows] for n in NUMBERS
    ]
    return np.column_stack([c.astype(object) for c in columns])


def make_columns(scale: bool):
    encode = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
    numbers = list(range(len(GROUPS), len(GROUPS) + len(NUMBERS)))
    return make_column_transformer(
        (encode, [0, 1]), (StandardScaler() if scale else "passthrough", numbers)
    )


class PlainRate:
    def fit(self, x, y):
        self.rate = y.mean()
        return self

    def predict_proba(self, x):
        return np.column_stack([np.full(len(x), 1 - self.rate), np.full(len(x), self.rate)])


class GroupRate:
    """The rate in each loan goal and type, pulled towards the overall rate when a group is small."""

    def fit(self, x, y, weight: int = 50):
        self.rate, self.rates = y.mean(), {}
        keys = [tuple(row) for row in x[:, :2]]
        for key in set(keys):
            inside = np.array([k == key for k in keys])
            self.rates[key] = (y[inside].sum() + weight * self.rate) / (inside.sum() + weight)
        return self

    def predict_proba(self, x):
        p = np.array([self.rates.get(tuple(row), self.rate) for row in x[:, :2]])
        return np.column_stack([1 - p, p])


def make(method: str):
    return {
        "plain rate": PlainRate,
        "rate by group": GroupRate,
        "logistic regression": lambda: make_pipeline(
            make_columns(True), LogisticRegression(max_iter=2000)
        ),
        "boosted trees": lambda: make_pipeline(
            make_columns(False),
            HistGradientBoostingClassifier(
                learning_rate=0.05, max_iter=150, max_leaf_nodes=12, min_samples_leaf=60,
                l2_regularization=5, random_state=0,
            ),
        ),
    }[method]()  # fmt: skip


def measure(y: np.ndarray, p: np.ndarray, full: bool = False) -> dict:
    result = {
        "log_loss": round(float(log_loss(y, p, labels=[0, 1])), 4),
        "brier": round(float(brier_score_loss(y, p)), 4),
        "auc": round(float(roc_auc_score(y, p)), 4),
    }
    if full:
        rng = np.random.default_rng(0)
        draws = [rng.integers(0, len(y), len(y)) for _ in range(500)]
        spread = np.quantile([roc_auc_score(y[d], p[d]) for d in draws], [0.025, 0.975])
        order = np.argsort(-p, kind="stable")
        top = order[: round(len(y) * 0.2)]
        result |= {
            "auc_range": [round(float(v), 4) for v in spread],
            "riskiest_fifth": {
                "applications": len(top),
                "cancelled_share": round(float(y[top].mean()), 4),
                "share_of_all_cancellations": round(float(y[top].sum() / y.sum()), 4),
            },
            "calibration": [
                {
                    "predicted": round(float(p[g].mean()), 4),
                    "actual": round(float(y[g].mean()), 4),
                    "applications": len(g),
                }
                for g in np.array_split(np.argsort(p, kind="stable"), 10)
            ],
        }
    return result


def prepare(db):
    data, known = inputs_at(db), outcomes(db)
    moments = data["moment"].astype("datetime64[D]").astype(object)
    has_outcome = np.array([c in known for c in data["case_id"]])
    rows = {
        name: np.flatnonzero(has_outcome & (moments >= start) & (moments < end))
        for name, (start, end) in PERIODS.items()
    }
    y = np.array([known.get(c, False) for c in data["case_id"]], int)
    return data, rows, y


def choose(db) -> dict:
    data, rows, y = prepare(db)
    learn, pick = rows["learn"], rows["choose"]
    scores = {
        m: measure(
            y[pick],
            make(m).fit(matrix(data, learn), y[learn]).predict_proba(matrix(data, pick))[:, 1],
        )
        for m in METHODS
    }
    best = min(s["log_loss"] for s in scores.values())
    chosen = next(m for m in METHODS if scores[m]["log_loss"] <= best + 0.002)
    return {
        "applications": {name: len(r) for name, r in rows.items() if name != "final"},
        "scores": scores,
        "chosen": chosen,
    }


def final(db, chosen: str) -> dict:
    """Scores the untouched period. It refits on learning data only, as the plan says."""
    data, rows, y = prepare(db)
    learn, last = rows["learn"], rows["final"]
    result = {"applications": len(last), "cancelled_share": round(float(y[last].mean()), 4)}
    for method in dict.fromkeys(["plain rate", chosen]):
        p = make(method).fit(matrix(data, learn), y[learn]).predict_proba(matrix(data, last))[:, 1]
        result[method] = measure(y[last], p, full=method != "plain rate")
    return result


def run(db, folder: Path, score_final: bool) -> dict:
    result = choose(db)
    path = folder / "early_warning.json"
    if score_final:
        result["final"] = final(db, result["chosen"])
    elif path.exists() and (old := json.loads(path.read_text(encoding="utf-8"))).get("final"):
        result["final"] = old["final"]
    save(path, result)
    return result
