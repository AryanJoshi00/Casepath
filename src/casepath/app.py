"""Serves the measured results and the live what-if question."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles

from . import analyse

WEB = Path(__file__).resolve().parents[2] / "web" / "dist"
Status = Literal["Being completed", "Offer sent", "Documents being checked", "Documents missing"]


def create_app(database: Path, results: Path, web: Path = WEB) -> FastAPI:
    app = FastAPI(title="Casepath")
    db = analyse.connect(database, read_only=True)

    @app.get("/api/results")
    def saved() -> dict:
        def read(name: str):
            return json.loads((results / name).read_text(encoding="utf-8"))

        return {
            "process": read("process.json"),
            "early_warning": read("early_warning.json"),
            "invented": results.name == "sample-results",
        }

    @app.get("/api/what-if")
    def what_if(status: Status, limit_days: float = Query(ge=0.25, le=30)) -> dict:
        return analyse.what_if(db.cursor(), status, limit_days)

    @app.get("/api/applications/{case_id}")
    def application(case_id: str) -> dict:
        cursor = db.cursor()
        found = analyse.records(
            cursor,
            "SELECT case_id, application_type, loan_goal, requested_amount, outcome, days FROM facts WHERE case_id = ?",
            [case_id],
        )
        if not found:
            raise HTTPException(404, "No application has that number.")
        steps = analyse.records(
            cursor,
            "SELECT status, strftime(ts, '%Y-%m-%d %H:%M') AS at, days, waits_on FROM steps "
            "LEFT JOIN waits_on USING (status) WHERE case_id = ? ORDER BY step",
            [case_id],
        )
        return found[0] | {"steps": steps}

    @app.get("/api/examples")
    def examples() -> list[dict]:
        """One ordinary application for each ending: the one closest to the median length."""
        return analyse.records(
            db.cursor(),
            """WITH m AS (SELECT outcome, median(days) AS middle FROM facts GROUP BY 1)
               SELECT outcome, arg_min(case_id, (abs(days - middle), case_id)) AS case_id
               FROM facts JOIN m USING (outcome) WHERE outcome <> 'Open' GROUP BY 1 ORDER BY 1""",
        )

    if web.exists():
        app.mount("/", StaticFiles(directory=web, html=True))
    return app
