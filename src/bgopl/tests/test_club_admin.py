"""Club owners: merge, split, move, new clubs. Needs PostgreSQL: set BGOPL_TEST_DSN."""

import pytest

for name in ("fastapi", "httpx2", "authlib", "itsdangerous", "sqlalchemy"):
    pytest.importorskip(name)

import httpx2
from fastapi import FastAPI
from fastapi.testclient import TestClient
from helpers_standard import klass, lifter, section, write_standard
from sqlalchemy import create_engine, update
from sqlalchemy.orm import Session as Db
from test_login import OURS, FakeGoogle, sign_up

from bgopl.db.models import Base, User
from bgopl.web.api import mount_api
from bgopl.web.auth import AuthSettings
from bgopl.web.login import mount_login
from bgopl.web.store import Store

IVAN = {"sex": "M", "name": "Ivan One"}


@pytest.fixture
def world(db_url, tmp_path):
    engine = create_engine(db_url)
    Base.metadata.create_all(engine)
    blocks = [section("Men"), klass(83.0)]
    for place, (who, club) in enumerate(
            [("Ivan One", "MNG"), ("Petar Two", "Em En Ji"), ("Georgi Three", "Atlas")], 1):
        blocks.append(lifter(who, 80.0, [200 - place], [130], [230], place=place, sex="M",
                             club=club, category=83.0))
    write_standard(tmp_path / "a.xlsx", blocks, date="2025-03-01")
    google = FakeGoogle()
    app = FastAPI()
    app.state.store = Store.load_dir(tmp_path)
    mount_api(app, app.state.store)
    mount_login(app, AuthSettings(db_url, "client-id", "secret"), httpx2.MockTransport(google))

    def person(who, is_admin=False):
        client = TestClient(app, base_url="http://localhost:8000", follow_redirects=False,
                            headers=OURS)
        google.claims = {"sub": who, "email": f"{who}@example.com"}
        assert sign_up(client, google).status_code == 204
        if is_admin:
            with Db(engine) as db:
                db.execute(update(User).where(User.google_sub == who).values(is_admin=True))
                db.commit()
        return client

    yield person
    engine.dispose()


def requests(admin):
    return admin.get("/api/admin/clubs").json()["requests"]


def grant(admin, client, club):
    assert client.post("/api/club-requests/own", json={"name": club}).status_code == 201
    [item] = requests(admin)
    r = admin.post(f"/api/admin/club-requests/{item['id']}", json={"action": "approve"})
    assert r.status_code == 204


def clubs(client):
    return {c["name"]: c["members"] for c in client.get("/api/clubs").json()}


def members(client, club):
    detail = client.get("/api/clubs/detail", params={"name": club}).json()
    return {m["name"]: m["current"] for m in detail["members"]}


def move(client, to, moved_on="2025-06-01"):
    return client.post("/api/moves", json={**IVAN, "to": to, "moved_on": moved_on})


def test_ownership_needs_an_admin(world):
    boss, ann = world("boss", is_admin=True), world("ann")
    assert ann.get("/api/club-status?name=MNG").json() == {"owner": False, "waiting": False}
    grant(boss, ann, "MNG")
    assert ann.get("/api/club-status?name=MNG").json()["owner"] is True
    assert ann.get("/api/admin/clubs").status_code == 403
    assert ann.post("/api/club-requests/own", json={"name": "Nowhere"}).status_code == 404


def test_merge_needs_both_clubs_and_can_be_undone(world):
    boss, ann = world("boss", is_admin=True), world("ann")
    grant(boss, ann, "MNG")
    body = {"keep": "MNG", "absorb": "Em En Ji"}
    assert ann.post("/api/clubs/merge", json=body).status_code == 403
    grant(boss, ann, "Em En Ji")
    assert ann.post("/api/clubs/merge", json=body).status_code == 204
    assert clubs(ann) == {"MNG": 2, "Atlas": 1}
    assert members(ann, "Em En Ji") == {"Ivan One": True, "Petar Two": True}
    [mine] = ann.get("/api/my/clubs").json()["clubs"]
    assert mine["merged"] == ["Em En Ji"]

    assert ann.post("/api/clubs/split", json={"name": "Em En Ji"}).status_code == 204
    assert clubs(ann) == {"MNG": 1, "Em En Ji": 1, "Atlas": 1}


def test_move_between_own_clubs_applies_at_once_and_keeps_history(world):
    boss, ann = world("boss", is_admin=True), world("ann")
    grant(boss, ann, "MNG")
    grant(boss, ann, "Atlas")
    assert move(ann, "Atlas", "2025-01-01").status_code == 400  # before the last result
    assert move(ann, "Atlas").json() == {"status": "approved"}
    assert members(ann, "MNG") == {"Ivan One": False}
    assert members(ann, "Atlas") == {"Georgi Three": True, "Ivan One": True}
    meet = ann.get("/api/meets/2025-03-01").json()
    assert "MNG" in [x["club"] for c in meet["classes"] for x in c["lifters"]]

    [done] = ann.get("/api/my/clubs").json()["moves"]
    assert ann.post(f"/api/moves/{done['id']}", json={"action": "reject"}).status_code == 204
    assert members(ann, "MNG") == {"Ivan One": True}


def test_move_into_another_owners_club_waits_for_them(world):
    boss, ann, bob = world("boss", is_admin=True), world("ann"), world("bob")
    grant(boss, ann, "MNG")
    grant(boss, bob, "Atlas")
    assert move(ann, "Atlas").json() == {"status": "pending"}
    assert members(ann, "MNG") == {"Ivan One": True}
    [waiting] = bob.get("/api/my/clubs").json()["moves"]
    assert waiting["can_accept"] is True
    url = f"/api/moves/{waiting['id']}"
    assert ann.post(url, json={"action": "approve"}).status_code == 403
    assert bob.post(url, json={"action": "approve"}).status_code == 204
    assert members(ann, "MNG") == {"Ivan One": False}


def test_a_stranger_cannot_move_or_split(world):
    boss, eve = world("boss", is_admin=True), world("eve")
    assert move(eve, "Atlas").status_code == 403
    assert boss.post("/api/clubs/merge",
                     json={"keep": "MNG", "absorb": "Atlas"}).status_code == 204
    assert eve.post("/api/clubs/split", json={"name": "Atlas"}).status_code == 403


def test_owner_asks_for_a_new_club(world):
    boss, ann = world("boss", is_admin=True), world("ann")
    new = {"name": "New Gym"}
    assert ann.post("/api/club-requests/new", json=new).status_code == 403
    grant(boss, ann, "MNG")
    assert ann.post("/api/club-requests/new", json={"name": "atlas"}).status_code == 409
    assert ann.post("/api/club-requests/new", json=new).status_code == 201
    [item] = requests(boss)
    boss.post(f"/api/admin/club-requests/{item['id']}", json={"action": "approve"})
    assert clubs(ann)["New Gym"] == 0
    assert move(ann, "New Gym").json() == {"status": "approved"}
    assert members(ann, "New Gym") == {"Ivan One": True}


def test_admin_can_remove_an_owner(world):
    boss, ann = world("boss", is_admin=True), world("ann")
    grant(boss, ann, "MNG")
    [owner] = boss.get("/api/admin/clubs").json()["owners"]
    url = f"/api/admin/clubs/{owner['club_id']}/owners/{owner['user_id']}"
    assert boss.delete(url).status_code == 204
    assert ann.get("/api/club-status?name=MNG").json()["owner"] is False
