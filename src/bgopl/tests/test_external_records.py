import json

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from bgopl.web.app import create_app

SNAPSHOT = {
    "generated_at": "2026-12-03T10:00:00+00:00",
    "stale_pages": 1,
    "sections": [{
        "key": "raw men all ages", "sex": "M", "equipment": "classic", "division": "",
        "title": "All ages", "stale": True, "fetched_at": "2026-12-01T10:00:00+00:00",
        "rows": [{"label": "100", "records": {
            "total": {"kg": 920, "lifter": "Emil Krastev", "date": "2026-01-31",
                      "fed": "IPF", "meet": "ipf/2601"}}}],
    }],
}


@pytest.fixture
def paths(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    return data, tmp_path / "opl.json"


def client(paths):
    data, snap = paths
    return TestClient(create_app(data, external_file=snap))


def test_no_snapshot_yet_is_an_empty_answer_not_an_error(paths):
    r = client(paths).get("/api/external-records")
    assert r.status_code == 200
    assert r.json()["sections"] == [] and r.json()["generated_at"] is None


def test_serves_the_snapshot_and_flags_stale_sections(paths):
    paths[1].write_text(json.dumps(SNAPSHOT))
    body = client(paths).get("/api/external-records").json()
    assert body["stale_pages"] == 1
    sec = body["sections"][0]
    assert sec["stale"] is True
    assert sec["rows"][0]["records"]["total"]["lifter"] == "Emil Krastev"


def test_picks_up_a_new_snapshot_without_a_restart(paths):
    c = client(paths)
    assert c.get("/api/external-records").json()["sections"] == []
    paths[1].write_text(json.dumps(SNAPSHOT))
    assert len(c.get("/api/external-records").json()["sections"]) == 1


def test_a_corrupt_file_keeps_the_last_good_snapshot(paths):
    paths[1].write_text(json.dumps(SNAPSHOT))
    c = client(paths)
    assert len(c.get("/api/external-records").json()["sections"]) == 1
    paths[1].write_text('{"sections": [ {"half written')
    assert len(c.get("/api/external-records").json()["sections"]) == 1
    paths[1].write_text(json.dumps({"sections": "nonsense"}))
    assert len(c.get("/api/external-records").json()["sections"]) == 1
