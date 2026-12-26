import json
import shutil

import numpy as np

from casepath import analyse, predict


def test_later_events_change_no_input(built, tmp_path):
    """Deletes everything that happened after each moment and compares the inputs."""
    with analyse.connect(built / "log.duckdb", read_only=True) as db:
        before = predict.inputs_at(db)
    copy = tmp_path / "cut.duckdb"
    shutil.copy(built / "log.duckdb", copy)
    with analyse.connect(copy) as db:
        removed = db.execute(
            "DELETE FROM events USING steps s WHERE s.case_id = events.case_id AND s.status = 'Offer sent' "
            "AND events.ts > s.ts + INTERVAL 7 DAY"
        ).fetchone()[0]
        after = predict.inputs_at(db)
    assert removed > 1000
    for name in before:
        assert np.array_equal(np.ma.filled(before[name], 0), np.ma.filled(after[name], 0)), name


def test_fields_filled_in_later_are_never_inputs():
    assert not predict.FILLED_IN_LATER & set(predict.NUMBERS + predict.GROUPS)
    assert not any(field in predict.INPUTS for field in predict.FILLED_IN_LATER)


def test_periods_leave_room_for_the_outcome():
    learn, choose, final = (predict.PERIODS[p] for p in ("learn", "choose", "final"))
    assert (choose[0] - learn[1]).days > 30
    assert learn[1] < choose[0] and choose[1] <= final[0]


def test_simpler_method_wins_a_near_tie(monkeypatch, db):
    losses = iter([0.60, 0.5015, 0.5010, 0.50])
    monkeypatch.setattr(predict, "measure", lambda *a, **k: {"log_loss": next(losses)})
    assert predict.choose(db)["chosen"] == "rate by group"


def test_rebuilding_keeps_the_saved_final_score(built, tmp_path):
    (tmp_path / "early_warning.json").write_text(json.dumps({"final": {"kept": True}}))
    with analyse.connect(built / "log.duckdb", read_only=True) as db:
        predict.run(db, tmp_path, score_final=False)
    assert json.loads((tmp_path / "early_warning.json").read_text())["final"] == {"kept": True}


def test_it_learns_what_was_planted(built):
    result = json.loads((built / "sample-results" / "early_warning.json").read_text())
    assert result["scores"]["logistic regression"]["auc"] > 0.55
