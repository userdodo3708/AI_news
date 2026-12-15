from fastapi.testclient import TestClient

from app.main import create_app


def test_healthz_ok():
    client = TestClient(create_app())
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_meta_endpoints_expose_versions():
    client = TestClient(create_app())
    scoring = client.get("/api/v1/meta/scoring").json()
    assert scoring["version"] == "scoring_v1"
    assert scoring["weights"] == {"importance": 0.45, "novelty": 0.30, "credibility": 0.25}
    heat = client.get("/api/v1/meta/heat").json()
    assert heat == {"version": "heat_v1", "a": 12.0, "b": 15.0, "c": 4.0, "d": 2.0}
