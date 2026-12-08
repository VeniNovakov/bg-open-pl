"""Lifter claims. Needs PostgreSQL: set BGOPL_TEST_DSN."""

import pytest

for name in ("fastapi", "httpx2", "authlib", "itsdangerous", "sqlalchemy"):
    pytest.importorskip(name)

import httpx2
from fastapi import FastAPI
from fastapi.testclient import TestClient
from helpers_standard import clean_blocks, write_standard
from sqlalchemy import create_engine, update
from sqlalchemy.orm import Session as Db
from test_login import OURS, FakeGoogle, sign_up

from bgopl.db.models import Base, User
from bgopl.web.auth import AuthSettings
from bgopl.web.login import mount_login
from bgopl.web.store import Store

VICTOR = {"sex": "M", "name": "Victor First"}
ANNA = {"sex": "F", "name": "Anna First"}


@pytest.fixture
def world(db_url, tmp_path):
    """Returns a function that signs up a person and gives their client."""
    engine = create_engine(db_url)
    Base.metadata.create_all(engine)
    write_standard(tmp_path / "a.xlsx", clean_blocks())
    google = FakeGoogle()
    app = FastAPI()
    app.state.store = Store.load_dir(tmp_path)
    mount_login(app, AuthSettings(db_url, "client-id", "secret"), httpx2.MockTransport(google))

    def person(who, is_admin=False):
        client = TestClient(app, base_url="http://localhost:8000", follow_redirects=False)
        google.claims = {"sub": who, "email": f"{who}@example.com"}
        assert sign_up(client, google).status_code == 204
        if is_admin:
            with Db(engine) as db:
                db.execute(update(User).where(User.google_sub == who).values(is_admin=True))
                db.commit()
        return client

    person.app = app
    yield person
    engine.dispose()


def claim(client, lifter):
    return client.post("/api/claims", json=lifter, headers=OURS)


def status(client, lifter):
    return client.get("/api/claims/lifter", params=lifter).json()


def decide(admin, claim_id, action):
    return admin.post(f"/api/admin/claims/{claim_id}", json={"action": action}, headers=OURS)


def waiting(admin):
    return {c["email"]: c for c in admin.get("/api/admin/claims").json()}


def test_claim_waits_for_an_admin_then_shows_as_claimed(world):
    ann, boss = world("ann"), world("boss", is_admin=True)
    anonymous = TestClient(world.app)
    assert status(ann, VICTOR) == {"claimed": False, "mine": None, "can_claim": True}
    assert claim(ann, VICTOR).status_code == 201
    assert status(ann, VICTOR) == {"claimed": False, "mine": "pending", "can_claim": False}
    assert status(anonymous, VICTOR) == {"claimed": False, "mine": None, "can_claim": False}

    assert decide(boss, waiting(boss)["ann@example.com"]["id"], "approve").status_code == 204
    assert status(ann, VICTOR)["mine"] == "approved"
    assert status(anonymous, VICTOR)["claimed"] is True


def test_one_lifter_per_account_and_one_account_per_lifter(world):
    ann, bob, boss = world("ann"), world("bob"), world("boss", is_admin=True)
    assert claim(ann, VICTOR).status_code == 201
    assert claim(ann, ANNA).status_code == 409
    assert claim(bob, VICTOR).status_code == 201  # both may ask, one gets it

    decide(boss, waiting(boss)["ann@example.com"]["id"], "approve")
    assert status(bob, VICTOR) == {"claimed": True, "mine": "rejected", "can_claim": False}
    assert list(waiting(boss)) == ["ann@example.com"]
    assert claim(bob, VICTOR).status_code == 409
    assert claim(bob, ANNA).status_code == 201


def test_revoke_and_withdraw_free_the_lifter(world):
    ann, boss = world("ann"), world("boss", is_admin=True)
    claim(ann, VICTOR)
    claim_id = waiting(boss)["ann@example.com"]["id"]
    decide(boss, claim_id, "approve")
    assert decide(boss, claim_id, "reject").status_code == 204
    assert status(ann, VICTOR) == {"claimed": False, "mine": "rejected", "can_claim": True}
    assert claim(ann, VICTOR).status_code == 201
    assert ann.delete("/api/claims/mine", headers=OURS).status_code == 204
    assert waiting(boss) == {} and status(ann, VICTOR)["can_claim"] is True


def test_only_known_lifters_and_only_signed_in_people(world):
    ann = world("ann")
    assert claim(ann, {"sex": "M", "name": "Nobody"}).status_code == 404
    assert claim(TestClient(world.app), VICTOR).status_code == 401
    assert ann.post("/api/claims", json=VICTOR).status_code == 403  # no CSRF header
    assert ann.get("/api/admin/claims").status_code == 403
    assert decide(ann, 1, "approve").status_code == 403


def test_admin_can_repoint_a_renamed_lifter(world):
    ann, boss = world("ann"), world("boss", is_admin=True)
    claim(ann, VICTOR)
    claim_id = waiting(boss)["ann@example.com"]["id"]
    store = world.app.state.store
    for rec in store.meets.values():
        for x in rec.lifters:
            if x.name == "Victor First":
                x.name = "Victor First (Beta)"
    assert waiting(boss)["ann@example.com"]["found"] is False
    r = boss.put(f"/api/admin/claims/{claim_id}/lifter", headers=OURS,
                 json={"name": "Victor First (Beta)"})
    assert r.status_code == 204
    row = waiting(boss)["ann@example.com"]
    assert (row["name"], row["found"]) == ("Victor First (Beta)", True)


def test_me_names_the_lifter_once_the_claim_is_approved(world):
    ann, boss = world("ann"), world("boss", is_admin=True)
    claim(ann, VICTOR)
    assert ann.get("/api/me").json()["user"]["lifter"] is None
    claim_id = waiting(boss)["ann@example.com"]["id"]
    decide(boss, claim_id, "approve")
    assert ann.get("/api/me").json()["user"]["lifter"] == VICTOR
    decide(boss, claim_id, "reject")
    assert ann.get("/api/me").json()["user"]["lifter"] is None
