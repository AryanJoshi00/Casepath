import pytest
from fastapi.testclient import TestClient

from casepath.app import create_app


@pytest.fixture
def client(built):
    return TestClient(create_app(built / "log.duckdb", built / "sample-results"))


def test_results_say_when_the_log_is_invented(client):
    body = client.get("/api/results").json()
    assert body["invented"] is True and body["process"]["overview"]["applications"] == 1500


def test_what_if_matches_the_saved_answer(client):
    saved = client.get("/api/results").json()["process"]["what_if"][0]
    live = client.get(
        "/api/what-if", params={"status": saved["status"], "limit_days": saved["limit_days"]}
    )
    assert live.json() == saved


@pytest.mark.parametrize(
    "query", [{"status": "Nonsense", "limit_days": 1}, {"status": "Offer sent", "limit_days": 0}]
)
def test_bad_questions_are_refused(client, query):
    assert client.get("/api/what-if", params=query).status_code == 422


def test_each_example_opens(client):
    for example in client.get("/api/examples").json():
        found = client.get(f"/api/applications/{example['case_id']}").json()
        assert (
            found["outcome"] == example["outcome"]
            and found["steps"][-1]["status"] == example["outcome"]
        )
    assert client.get("/api/applications/nope").status_code == 404
