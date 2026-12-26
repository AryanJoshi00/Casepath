import pytest

from casepath import ingest

TRACE = """<log><trace><string key="concept:name" value="A1"/><float key="RequestedAmount" value="5000"/>
<event><string key="concept:name" value="A_Create Application"/><date key="time:timestamp" value="2016-01-01T10:00:00.000+01:00"/>
<string key="unused" value="x"/></event></trace></log>"""


def test_reads_one_application_at_a_time(tmp_path):
    path = tmp_path / "log.xes"
    path.write_text(TRACE)
    case, events = next(ingest.read_cases(path))
    assert case == {"case_id": "A1", "requested_amount": "5000"}
    assert events == [{"activity": "A_Create Application", "ts": "2016-01-01T10:00:00.000+01:00"}]


def test_a_changed_download_is_thrown_away(tmp_path):
    path = tmp_path / "log.xes.gz"
    path.write_bytes(b"not the log")
    with pytest.raises(RuntimeError, match="checksum"):
        ingest.download(path)
    assert not path.exists()


def test_times_are_stored_in_utc(tmp_path):
    from casepath.analyse import connect

    path = tmp_path / "log.xes"
    path.write_text(TRACE)
    ingest.load(path, tmp_path / "log.duckdb")
    with connect(tmp_path / "log.duckdb") as db:
        assert str(db.execute("SELECT ts FROM events").fetchone()[0]) == "2016-01-01 09:00:00"
