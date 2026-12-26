"""Measures the process. Every number the app and the documents show starts here."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import numpy as np
import statsmodels.api as sm

ENDINGS = ("Approved", "Denied", "Cancelled")


def connect(database: Path | str, read_only: bool = False) -> duckdb.DuckDBPyConnection:
    settings = {"memory_limit": "1GB", "threads": 4}
    return duckdb.connect(str(database), read_only=read_only, config=settings)


def build_tables(db: duckdb.DuckDBPyConnection) -> None:
    db.execute(Path(__file__).with_name("tables.sql").read_text(encoding="utf-8"))


def records(db: duckdb.DuckDBPyConnection, sql: str, values: list | None = None) -> list[dict]:
    result = db.execute(sql, values or [])
    names = [column[0] for column in result.description]

    def plain(value):
        return round(value, 4) if isinstance(value, float) else value

    return [dict(zip(names, map(plain, row), strict=True)) for row in result.fetchall()]


def overview(db) -> dict:
    row = records(
        db,
        """SELECT count(*) AS applications, (SELECT count(*) FROM events) AS events,
             count(*) FILTER (WHERE outcome = 'Approved') AS approved,
             count(*) FILTER (WHERE outcome = 'Denied') AS denied,
             count(*) FILTER (WHERE outcome = 'Cancelled') AS cancelled,
             count(*) FILTER (WHERE outcome = 'Open') AS still_open,
             median(days) FILTER (WHERE outcome = 'Approved') AS approved_median_days,
             quantile_cont(days, 0.9) FILTER (WHERE outcome = 'Approved') AS approved_p90_days,
             count(*) FILTER (WHERE offer_sent IS NOT NULL) AS offers_sent,
             count(*) FILTER (WHERE first_check IS NOT NULL) AS documents_returned,
             strftime(min(started), '%Y-%m-%d') AS first_day, strftime(max(started), '%Y-%m-%d') AS last_day
           FROM facts""",
    )[0]
    return row


def flow(db) -> list[dict]:
    """The process map: how often each status follows another, and how long it takes."""
    return records(
        db,
        """SELECT status AS source, next_status AS target, count(*) AS times,
             count(DISTINCT case_id) AS applications, median(days) AS median_days,
             quantile_cont(days, 0.9) AS p90_days
           FROM steps WHERE next_status IS NOT NULL GROUP BY ALL ORDER BY times DESC, source, target""",
    )


def variants(db, top: int = 10) -> dict:
    rows = records(
        db,
        """WITH paths AS (SELECT case_id, string_agg(status, ' > ' ORDER BY step) AS path FROM steps GROUP BY 1)
           SELECT path, count(*) AS applications, median(f.days) AS median_days
           FROM paths JOIN facts f USING (case_id) GROUP BY path ORDER BY applications DESC, path""",
    )
    total = sum(row["applications"] for row in rows)
    shown = rows[:top]
    return {
        "different_paths": len(rows),
        "top_share": round(sum(row["applications"] for row in shown) / total, 4),
        "top": shown,
    }


def waiting(db) -> dict:
    """Where the time goes. Medians can hide rare long waits, so the 90th percentile is there too."""
    by_status = records(
        db,
        """SELECT status, waits_on, count(*) AS visits, count(DISTINCT case_id) AS applications,
             median(days) AS median_days, quantile_cont(days, 0.9) AS p90_days, sum(days) AS total_days
           FROM steps JOIN waits_on USING (status) WHERE next_status IS NOT NULL
           GROUP BY ALL ORDER BY total_days DESC""",
    )
    approved = records(
        db,
        """SELECT waits_on, sum(s.days) / (SELECT count(*) FROM facts WHERE outcome = 'Approved') AS mean_days
           FROM steps s JOIN waits_on USING (status) JOIN facts f USING (case_id)
           WHERE f.outcome = 'Approved' AND next_status IS NOT NULL GROUP BY 1 ORDER BY 1""",
    )
    # A task left open overnight is not work, so spells over 2 hours are capped and counted.
    tasks = records(
        db,
        """WITH totals AS (
             SELECT task, case_id, sum(least(minutes, 120)) AS minutes,
               count(*) FILTER (WHERE minutes > 120) AS capped, count(*) AS spells FROM work GROUP BY ALL)
           SELECT task, count(*) AS applications, median(minutes) AS median_minutes,
             quantile_cont(minutes, 0.9) AS p90_minutes, sum(capped) / sum(spells) AS capped_share
           FROM totals GROUP BY task HAVING count(*) >= 200 ORDER BY sum(minutes) DESC""",
    )
    return {"by_status": by_status, "approved_mean_days": approved, "hands_on": tasks}


def documents(db) -> dict:
    """Missing-document requests, and why the obvious comparison is wrong."""
    naive = records(
        db,
        """SELECT times_missing > 0 AS asked_again, count(*) AS applications,
             avg((outcome = 'Approved')::INT) AS approved_share FROM facts
           WHERE outcome <> 'Open' GROUP BY 1 ORDER BY 1""",
    )
    returned = records(
        db,
        """SELECT least(times_missing, 4) AS requests, count(*) AS applications,
             avg((outcome = 'Approved')::INT) AS approved_share,
             median(date_diff('second', first_check, ended) / 86400.0)
               FILTER (WHERE outcome = 'Approved') AS median_days_to_approval
           FROM facts WHERE first_check IS NOT NULL AND outcome <> 'Open' GROUP BY 1 ORDER BY 1""",
    )
    return {"all_applications": naive, "after_documents_arrive": returned}


def silence(db) -> dict:
    """What happens after the offer is sent, by day, counting unfinished cases correctly."""
    rows = db.execute(
        """SELECT coalesce(days, date_diff('second', ts, (SELECT max(ts) FROM events)) / 86400.0),
             next_status FROM steps WHERE status = 'Offer sent'"""
    ).fetchall()
    time = np.array([r[0] for r in rows], float)
    kind = np.array([r[1] or "Open" for r in rows])
    curve, reply, cancel, left = [], 0.0, 0.0, 1.0
    # Aalen-Johansen: competing ends, with open cases leaving the group when the log stops.
    for day in range(41):
        waiting_now = int((time >= day).sum())
        curve.append(
            {
                "day": day,
                "waiting": waiting_now,
                "replied": round(reply, 4),
                "cancelled": round(cancel, 4),
            }
        )
        inside = (time >= day) & (time < day + 1)
        if waiting_now:
            gone_c = int((inside & (kind == "Cancelled")).sum())
            gone_r = int(
                (
                    inside
                    & np.isin(
                        kind, ["Documents being checked", "Documents missing", "Approved", "Denied"]
                    )
                ).sum()
            )
            reply += left * gone_r / waiting_now
            cancel += left * gone_c / waiting_now
            left *= 1 - (gone_c + gone_r) / waiting_now
    cancelled = int((kind == "Cancelled").sum())
    on_day_30 = int(((kind == "Cancelled") & (time >= 30) & (time < 31)).sum())
    total = db.execute("SELECT count(*) FROM facts WHERE outcome = 'Cancelled'").fetchone()[0]
    return {
        "offers": len(time), "cancelled_while_waiting": cancelled,
        "share_of_all_cancellations": round(cancelled / total, 4),
        "cancelled_on_day_30": on_day_30, "curve": curve,
    }  # fmt: skip


def rules(db) -> list[dict]:
    """Checks a written picture of the process. The bank's own rules are not public."""
    checks = [
        (
            "One person made the offer and approved the loan",
            "Two pairs of eyes are a common control in lending. The log does not say whether this bank requires it.",
            "SELECT count(DISTINCT case_id) FROM facts f WHERE outcome = 'Approved' AND EXISTS ("
            "SELECT 1 FROM steps s JOIN events a ON a.case_id = s.case_id AND a.activity = 'O_Accepted' "
            "JOIN events c ON c.case_id = s.case_id AND c.activity = 'O_Created' AND c.offer_ref = a.offer_ref "
            "WHERE s.case_id = f.case_id AND s.status = 'Approved' AND s.worker = c.worker)",
            "outcome = 'Approved'",
        ),
        (
            "Approved straight from 'documents missing', with no new check recorded",
            "Either the last check was not recorded, or files were accepted while still marked missing.",
            "SELECT count(DISTINCT case_id) FROM steps WHERE status = 'Documents missing' AND next_status = 'Approved'",
            "outcome = 'Approved'",
        ),
        (
            "A decision was made with no document check at all",
            "Approvals or refusals that skipped the check.",
            "SELECT count(*) FROM facts WHERE outcome IN ('Approved', 'Denied') AND first_check IS NULL",
            "outcome IN ('Approved', 'Denied')",
        ),
        (
            "More than one ending",
            "An application should end once.",
            "SELECT count(*) FROM (SELECT case_id FROM events WHERE activity IN ('A_Pending', 'A_Denied', 'A_Cancelled') "
            "GROUP BY 1 HAVING count(*) > 1)",
            "outcome <> 'Open'",
        ),
        (
            "Offer sent and still open more than 45 days later",
            "Silent applications normally close after 30 days.",
            "SELECT count(*) FROM (SELECT case_id FROM steps WHERE status = 'Offer sent' AND "
            "coalesce(days, date_diff('second', ts, (SELECT max(ts) FROM events)) / 86400.0) > 45)",
            "offer_sent IS NOT NULL",
        ),
    ]
    found = []
    for name, note, sql, group in checks:
        broken = db.execute(sql).fetchone()[0]
        of = db.execute(f"SELECT count(*) FROM facts WHERE {group}").fetchone()[0]
        found.append({"rule": name, "note": note, "applications": broken, "of": of})
    return found


def adjust(p: np.ndarray) -> np.ndarray:
    """Benjamini-Hochberg: with many comparisons, some look interesting by luck."""
    order = np.argsort(p)
    ranked = p[order] * len(p) / np.arange(1, len(p) + 1)
    fixed = np.empty(len(p))
    fixed[order] = np.minimum(np.minimum.accumulate(ranked[::-1])[::-1], 1)
    return fixed


def follow_up(db) -> dict:
    """Among customers silent for 7 days: does another call by then go with more replies?

    Both groups are silent at the same moment, so nobody is counted as "called" merely because
    they waited longer. It still shows what goes together, not what causes what.
    """
    rows = db.execute(
        """WITH silent AS (
             SELECT s.case_id, s.ts, s.next_status, f.application_type, f.loan_goal, f.requested_amount,
               f.online, s.ts + INTERVAL 7 DAY AS moment
             FROM steps s JOIN facts f USING (case_id)
             WHERE s.status = 'Offer sent' AND (s.next_ts IS NULL OR s.next_ts > s.ts + INTERVAL 7 DAY)
               AND s.ts + INTERVAL 52 DAY <= (SELECT max(ts) FROM events))
           SELECT coalesce(next_status, 'Open') = 'Cancelled',
             EXISTS (SELECT 1 FROM events e WHERE e.case_id = silent.case_id
               AND e.activity = 'W_Call after offers' AND e.transition = 'resume'
               AND e.ts > silent.ts + INTERVAL 1 HOUR AND e.ts <= silent.moment),
             application_type = 'Limit raise', online, ln(1 + requested_amount),
             loan_goal = 'Existing loan takeover', loan_goal = 'Home improvement', loan_goal = 'Car',
             month(ts)
           FROM silent"""
    ).fetchall()
    data = np.array(rows, float)
    lost, called = data[:, 0], data[:, 1].astype(bool)
    names = ["Called again within 7 days", "Asked to raise a limit", "Applied online", "Larger amount (1 SD)",
             "To take over a loan", "Home improvement", "Car"]  # fmt: skip
    x = data[:, 1:8].copy()
    x[:, 3] = (x[:, 3] - x[:, 3].mean()) / x[:, 3].std()
    months = data[:, 8]
    dummies = np.column_stack(
        [months == m for m in sorted(set(months))[1:]] or [np.zeros((len(x), 0))]
    )
    # Drop columns that never vary, as happens in small test data.
    keep = [i for i in range(x.shape[1]) if x[:, i].std() > 0]
    fit = sm.Logit(lost, sm.add_constant(np.column_stack([x[:, keep], dummies]).astype(float))).fit(
        disp=0, method="lbfgs", maxiter=2000
    )
    count = len(keep)
    low, high = fit.conf_int()[1 : count + 1].T
    fixed = adjust(fit.pvalues[1 : count + 1])
    return {
        "silent_after_7_days": len(data),
        "cancelled_share": round(float(lost.mean()), 4),
        "called": {"applications": int(called.sum()), "cancelled_share": round(float(lost[called].mean()), 4)},
        "not_called": {"applications": int((~called).sum()), "cancelled_share": round(float(lost[~called].mean()), 4)},
        "odds_of_cancelling": [
            {
                "factor": names[i], "odds_ratio": round(float(np.exp(fit.params[k + 1])), 3),
                "low": round(float(np.exp(low[k])), 3), "high": round(float(np.exp(high[k])), 3),
                "adjusted_p": round(float(fixed[k]), 5),
            }
            for k, i in enumerate(keep)
        ],
    }  # fmt: skip


def what_if(db, status: str, limit_days: float) -> dict:
    """Replays approved applications with every wait in one status cut to at most `limit_days`."""
    row = db.execute(
        """WITH replay AS (
             SELECT f.case_id, f.days AS before,
               f.days - sum(CASE WHEN s.status = ? THEN greatest(s.days - ?, 0) ELSE 0 END) AS after
             FROM facts f JOIN steps s USING (case_id)
             WHERE f.outcome = 'Approved' AND s.next_status IS NOT NULL GROUP BY f.case_id, f.days)
           SELECT count(*), count(*) FILTER (WHERE after < before - 1e-9), median(before), median(after),
             quantile_cont(before, 0.9), quantile_cont(after, 0.9) FROM replay""",
        [status, limit_days],
    ).fetchone()
    names = ["applications", "changed", "median_before", "median_after", "p90_before", "p90_after"]
    return {
        "status": status, "limit_days": limit_days,
        **{n: round(v, 2) if isinstance(v, float) else v for n, v in zip(names, row, strict=True)},
    }  # fmt: skip


def everything(db) -> dict:
    return {
        "overview": overview(db),
        "flow": flow(db),
        "variants": variants(db),
        "waiting": waiting(db),
        "documents": documents(db),
        "silence": silence(db),
        "rules": rules(db),
        "follow_up": follow_up(db),
        "what_if": [
            what_if(db, status, limit)
            for status in (
                "Documents being checked",
                "Documents missing",
                "Offer sent",
                "Being completed",
            )
            for limit in (1.0, 2.0, 3.0)
        ],
    }


def save(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=1) + "\n", encoding="utf-8", newline="\n")
