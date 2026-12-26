"""Downloads the event log and streams it into DuckDB.

The XES file is about 550 MB once unpacked, so it is read one application at a time.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from xml.etree.ElementTree import iterparse

import duckdb

URL = (
    "https://data.4tu.nl/file/34c3f44b-3101-4ea9-8281-e38905c68b8d/"
    "f3aec4f7-d52c-4217-82f4-57d719a8298c"
)
SHA256 = "183c5e5189282779c811c78c33ff936351b3dd201165d612211fc220936f8249"

CASE_FIELDS = {
    "concept:name": "case_id",
    "ApplicationType": "application_type",
    "LoanGoal": "loan_goal",
    "RequestedAmount": "requested_amount",
}
EVENT_FIELDS = {
    "EventID": "event_id",
    "concept:name": "activity",
    "lifecycle:transition": "transition",
    "time:timestamp": "ts",
    "org:resource": "worker",
    "Action": "action",
    "EventOrigin": "origin",
    "OfferID": "offer_ref",
    "OfferedAmount": "offered_amount",
    "MonthlyCost": "monthly_cost",
    "NumberOfTerms": "terms",
    "CreditScore": "credit_score",
    "Accepted": "accepted",
    "Selected": "selected",
}


def download(path: Path, url: str = URL) -> Path:
    """Fetches the log once. A file that does not match the checksum is thrown away."""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        urllib.request.urlretrieve(url, part)
        part.replace(path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        path.unlink()
        raise RuntimeError("The download does not match its checksum. Try again later.")
    return path


def read_cases(path: Path) -> Iterator[tuple[dict, list[dict]]]:
    """Yields one application at a time with its events, in file order."""
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rb") as stream:
        steps = iterparse(stream, events=("start", "end"))
        _, root = next(steps)
        for kind, element in steps:
            if kind != "end" or element.tag.rpartition("}")[2] != "trace":
                continue
            case, events = {}, []
            for child in element:
                if child.tag.rpartition("}")[2] == "event":
                    values = {a.get("key"): a.get("value") for a in child}
                    events.append(
                        {EVENT_FIELDS[k]: v for k, v in values.items() if k in EVENT_FIELDS}
                    )
                elif child.get("key") in CASE_FIELDS:
                    case[CASE_FIELDS[child.get("key")]] = child.get("value")
            yield case, events
            root.clear()


def load(path: Path, database: Path) -> None:
    """Writes the raw tables `cases` and `events`. Values are typed, never corrected."""
    database.parent.mkdir(parents=True, exist_ok=True)
    database.unlink(missing_ok=True)
    cases_csv, events_csv = database.with_suffix(".cases.csv"), database.with_suffix(".events.csv")
    case_names, event_names = list(CASE_FIELDS.values()), list(EVENT_FIELDS.values())
    with (
        cases_csv.open("w", newline="", encoding="utf-8") as c,
        events_csv.open("w", newline="", encoding="utf-8") as e,
    ):
        case_rows, event_rows = csv.writer(c), csv.writer(e)
        case_rows.writerow(case_names)
        event_rows.writerow(["case_id", "position", *event_names])
        for case, events in read_cases(path):
            case_rows.writerow([case.get(n) for n in case_names])
            for position, event in enumerate(events):
                event_rows.writerow(
                    [case["case_id"], position, *(event.get(n) for n in event_names)]
                )
    db = duckdb.connect(str(database), config={"memory_limit": "1GB", "threads": 4})
    db.execute(
        "CREATE TABLE cases AS SELECT case_id, application_type, loan_goal, "
        "requested_amount::DOUBLE AS requested_amount "
        "FROM read_csv(?, all_varchar = true, header = true)",
        [cases_csv.as_posix()],
    )
    db.execute(
        """CREATE TABLE events AS SELECT case_id, position::INTEGER AS position, event_id, activity,
             transition, ts::TIMESTAMPTZ AT TIME ZONE 'UTC' AS ts, worker, action, origin, offer_ref,
             offered_amount::DOUBLE AS offered_amount, monthly_cost::DOUBLE AS monthly_cost,
             terms::INTEGER AS terms, credit_score::DOUBLE AS credit_score,
             accepted::BOOLEAN AS accepted, selected::BOOLEAN AS selected
           FROM read_csv(?, all_varchar = true, header = true)""",
        [events_csv.as_posix()],
    )
    db.close()
    cases_csv.unlink()
    events_csv.unlink()
