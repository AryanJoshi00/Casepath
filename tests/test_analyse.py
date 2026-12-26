import numpy as np
import pytest

from casepath import analyse


def tiny(rows):
    """Builds the tables from (case, activity, day) rows."""
    db = analyse.connect(":memory:")
    db.execute(
        "CREATE TABLE cases (case_id TEXT, application_type TEXT, loan_goal TEXT, requested_amount DOUBLE)"
    )
    db.execute(
        "CREATE TABLE events (case_id TEXT, position INT, event_id TEXT, activity TEXT, transition TEXT, "
        "ts TIMESTAMP, worker TEXT, offer_ref TEXT)"
    )
    for case in dict.fromkeys(r[0] for r in rows):
        db.execute("INSERT INTO cases VALUES (?, 'New credit', 'Car', 1000)", [case])
    for n, (case, activity, day) in enumerate(rows):
        db.execute(
            "INSERT INTO events VALUES (?, ?, ?, ?, 'complete', TIMESTAMP '2016-01-01' + INTERVAL (?) HOUR, 'U', NULL)",
            [case, n, f"e{n}", activity, int(day * 24)],
        )
    analyse.build_tables(db)
    return db


APPROVED = [("a", "A_Create Application", 0), ("a", "A_Complete", 1), ("a", "A_Validating", 5),
            ("a", "A_Incomplete", 8), ("a", "A_Validating", 10), ("a", "A_Pending", 14)]  # fmt: skip


def test_waits_are_measured_and_put_on_the_right_side():
    waits = {w["status"]: w for w in analyse.waiting(tiny(APPROVED))["by_status"]}
    assert waits["Offer sent"]["total_days"] == 4 and waits["Offer sent"]["waits_on"] == "customer"
    assert waits["Documents being checked"]["total_days"] == 7
    assert waits["Documents being checked"]["visits"] == 2


def test_shorter_checks_shorten_only_the_checks():
    result = analyse.what_if(tiny(APPROVED), "Documents being checked", 2)
    # Waits of 3 and 4 days become 2 and 2.
    assert (result["median_before"], result["median_after"], result["changed"]) == (14, 11, 1)


def test_a_limit_longer_than_every_wait_changes_nothing():
    result = analyse.what_if(tiny(APPROVED), "Documents being checked", 30)
    assert result["median_before"] == result["median_after"] and result["changed"] == 0


def test_events_after_the_first_ending_do_not_count():
    db = tiny([*APPROVED, ("a", "A_Cancelled", 20)])
    assert db.execute("SELECT outcome, days FROM facts").fetchone() == ("Approved", 14)
    assert analyse.rules(db)[3]["applications"] == 1


def test_unfinished_cases_leave_the_silence_curve_without_counting_as_an_ending():
    # One replies on day 2, one is cancelled on day 10, one is still open when the log ends on day 5.
    db = tiny([
        ("a", "A_Complete", 0), ("a", "A_Validating", 2),
        ("b", "A_Complete", 0), ("b", "A_Cancelled", 10),
        ("c", "A_Complete", 5),
    ])  # fmt: skip
    curve = {p["day"]: p for p in analyse.silence(db)["curve"]}
    assert curve[3]["replied"] == pytest.approx(1 / 3, abs=1e-4)
    # Case c left on day 5, so b is the only one waiting on day 10 and takes all that remains.
    assert curve[6]["waiting"] == 1
    assert curve[11]["cancelled"] == pytest.approx(2 / 3, abs=1e-4)


def test_curve_never_adds_up_to_more_than_everyone(db):
    curve = analyse.silence(db)["curve"]
    assert all(p["replied"] + p["cancelled"] <= 1 + 1e-6 for p in curve)
    assert all(b["replied"] >= a["replied"] for a, b in zip(curve, curve[1:], strict=False))


def test_flow_counts_every_step_once(db):
    steps = db.execute("SELECT count(*) FROM steps WHERE next_status IS NOT NULL").fetchone()[0]
    assert sum(f["times"] for f in analyse.flow(db)) == steps


def test_adjusted_p_values_match_a_worked_example():
    fixed = analyse.adjust(np.array([0.01, 0.04, 0.03, 0.5]))
    assert fixed == pytest.approx([0.04, 0.0533, 0.0533, 0.5], abs=1e-3)


def test_outcomes_add_up(db):
    o = analyse.overview(db)
    assert (
        o["approved"] + o["denied"] + o["cancelled"] + o["still_open"] == o["applications"] == 1500
    )
