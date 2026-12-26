"""Writes a small invented log in the same format, so tests and CI never need the real data."""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from pathlib import Path
from xml.sax.saxutils import quoteattr

GOALS = ["Car", "Home improvement", "Existing loan takeover", "Unknown"]
OFFER_FIELDS = [
    "OfferedAmount",
    "MonthlyCost",
    "NumberOfTerms",
    "CreditScore",
    "Accepted",
    "Selected",
]


def write(path: Path, applications: int = 1500, seed: int = 7) -> Path:
    rng = random.Random(seed)
    lines = ['<?xml version="1.0"?><log xmlns="http://www.xes-standard.org/">']
    number = 0
    for case in range(applications):
        now = datetime(2016, 1, 1, 8) + timedelta(days=365 * case / applications)
        online, goal = rng.random() < 0.6, rng.choice(GOALS)
        kind = "Limit raise" if rng.random() < 0.1 else "New credit"
        amount = rng.choice([5000, 10000, 20000, 40000])
        # Some customers are more likely to go quiet, so a model has something to find.
        quiet = rng.random() < 0.2 + 0.2 * online + 0.15 * (goal == "Car")
        events: list[dict] = []

        def add(name, move="complete", hours=0.0, worker=None, events=events, **more):
            nonlocal now, number
            now += timedelta(hours=hours)
            number += 1
            events.append(
                {"EventID": f"E{number}", "concept:name": name, "lifecycle:transition": move,
                 "time:timestamp": now.isoformat(timespec="milliseconds") + "+00:00",
                 "org:resource": worker or f"User_{rng.randint(1, 20)}", **more}
            )  # fmt: skip
            return events[-1]

        add("A_Create Application")
        if online:
            add("A_Submitted", hours=0.01)
        add("A_Concept", hours=0.02)
        add("W_Complete application", "start")
        add("W_Complete application", "suspend", hours=0.2)
        add("A_Accepted", hours=rng.uniform(1, 60))
        offer = add(
            "O_Create Offer", hours=0.05, OfferedAmount=amount, MonthlyCost=amount / 60,
            NumberOfTerms=60, CreditScore=0 if quiet else 800, Accepted=True, Selected=not quiet,
        )  # fmt: skip
        ref = offer["EventID"]
        add("O_Created", OfferID=ref)
        add("O_Sent (mail and online)", hours=0.01, OfferID=ref)
        add("W_Call after offers", "start")
        add("A_Complete")
        add("W_Call after offers", "suspend", hours=0.02)
        if quiet:
            add("W_Call after offers", "resume", hours=72)
            add("W_Call after offers", "suspend", hours=0.05)
            add("A_Cancelled", hours=24 * 30.5 - 72.07, worker="User_1")
            add("O_Cancelled", OfferID=ref)
        else:
            add("A_Validating", hours=24 * rng.uniform(2, 20))
            for _ in range(rng.choice([0, 1, 1, 2])):
                add("A_Incomplete", hours=rng.uniform(5, 60))
                add("A_Validating", hours=rng.uniform(5, 90))
            good = rng.random() < 0.85
            if good:
                add("O_Accepted", hours=rng.uniform(5, 60), OfferID=ref)
            add("A_Pending" if good else "A_Denied")
        lines.append(
            f'<trace><string key="concept:name" value="Application_{case}"/>'
            f'<string key="ApplicationType" value="{kind}"/><string key="LoanGoal" value={quoteattr(goal)}/>'
            f'<float key="RequestedAmount" value="{amount}"/>'
        )
        for event in events:
            values = "".join(
                f'<string key="{k}" value={quoteattr(str(v).lower() if isinstance(v, bool) else str(v))}/>'
                for k, v in event.items()
            )
            lines.append(f"<event>{values}</event>")
        lines.append("</trace>")
    lines.append("</log>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
