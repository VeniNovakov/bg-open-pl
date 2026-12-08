import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient
from helpers_standard import klass, lifter, section, write_standard

from bgopl.web.app import create_app


def _meet(path, date, rows):
    blocks = [section("Men"), klass(83.0)]
    for place, (name, club) in enumerate(rows, 1):
        blocks.append(lifter(name, 80.0, [200 - place], [130], [230], place=place, sex="M",
                             club=club, category=83.0))
    write_standard(path, blocks, date=date)


@pytest.fixture
def data_dir(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    _meet(folder / "a.xlsx", "2025-01-01", [("Ivan Mover", "Mar.13"), ("Petar Stayer", "Mar.13")])
    _meet(folder / "b.xlsx", "2026-01-01", [("Ivan Mover", "A/B"), ("Petar Stayer", "mar.13")])
    return folder


@pytest.fixture
def client(data_dir):
    return TestClient(create_app(data_dir))


def detail(client, name):
    return client.get("/api/clubs/detail", params={"name": name})


def test_clubs_are_listed_once_whatever_the_letter_case(client):
    clubs = {c["name"]: c for c in client.get("/api/clubs").json()}
    assert set(clubs) == {"Mar.13", "A/B"}
    assert clubs["Mar.13"] == {"name": "Mar.13", "members": 1, "lifters": 2, "meets": 2,
                               "last_meet": "2026-01-01"}


def test_a_lifter_who_moved_is_a_former_member(client):
    club = detail(client, "Mar.13").json()
    assert {m["name"]: m["current"] for m in club["members"]} == {
        "Ivan Mover": False, "Petar Stayer": True}
    assert [m["slug"] for m in club["meets"]] == ["2026-01-01", "2025-01-01"]


def test_best_lifters_count_only_results_for_that_club(client):
    [group] = detail(client, "A/B").json()["best"]
    assert (group["sex"], group["equipment"]) == ("M", "classic")
    assert [(r["rank"], r["lifter"]["name"], r["lifter"]["meet"]) for r in group["rows"]] == [
        (1, "Ivan Mover", "2026-01-01")]


def test_unknown_club_is_404(client):
    assert detail(client, "Nobody").status_code == 404


def test_hidden_lifters_are_left_out(data_dir, tmp_path):
    hide = tmp_path / "hide.txt"
    hide.write_text("Ivan Mover\n", encoding="utf-8")
    client = TestClient(create_app(data_dir, hide))
    assert [c["name"] for c in client.get("/api/clubs").json()] == ["Mar.13"]
