"""Sign-in against a stand-in for Google. The database tests need BGOPL_TEST_DSN."""

import time
from urllib.parse import parse_qs, urlsplit

import pytest

for name in ("fastapi", "httpx2", "authlib", "itsdangerous", "sqlalchemy"):
    pytest.importorskip(name)

import httpx2
from fastapi import FastAPI
from fastapi.testclient import TestClient
from joserfc import jwt
from joserfc.jwk import RSAKey
from sqlalchemy import create_engine, func, select, update
from sqlalchemy.orm import Session as Db

from bgopl.db.make_admin import make_admin
from bgopl.db.models import Base, Session, User
from bgopl.web.app import create_app
from bgopl.web.auth import AuthSettings
from bgopl.web.login import mount_login

OURS = {"X-Requested-With": "bgopl"}


class FakeGoogle:
    def __init__(self):
        self.key = RSAKey.generate_key(2048, {"kid": "k1"}, auto_kid=False)
        self.signing_key = self.key
        self.claims = {"sub": "g-1", "email": "lifter@example.com"}
        self.nonce = None

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if path.endswith("openid-configuration"):
            return httpx2.Response(200, json={
                "issuer": "https://accounts.google.com",
                "authorization_endpoint": "https://accounts.google.com/auth",
                "token_endpoint": "https://accounts.google.com/token",
                "jwks_uri": "https://accounts.google.com/certs"})
        if path == "/certs":
            return httpx2.Response(200, json={"keys": [self.key.as_dict(private=False)]})
        now = int(time.time())
        claims = {"iss": "https://accounts.google.com", "aud": "client-id", "iat": now,
                  "exp": now + 300, "nonce": self.nonce, **self.claims}
        return httpx2.Response(200, json={
            "access_token": "a", "token_type": "Bearer",
            "id_token": jwt.encode({"alg": "RS256", "kid": "k1"}, claims, self.signing_key)})


@pytest.fixture
def google():
    return FakeGoogle()


@pytest.fixture
def engine(db_url):
    engine = create_engine(db_url)
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def client(google, engine, db_url):
    app = FastAPI()
    mount_login(app, AuthSettings(db_url, "client-id", "secret"), httpx2.MockTransport(google))
    return TestClient(app, base_url="http://localhost:8000", follow_redirects=False)


def come_back_from_google(client, google):
    r = client.get("/api/auth/google/login")
    query = parse_qs(urlsplit(r.headers["location"]).query)
    assert query["scope"] == ["openid email"] and query["code_challenge_method"] == ["S256"]
    assert query["redirect_uri"] == ["http://localhost:8000/api/auth/google/callback"]
    google.nonce = query["nonce"][0]
    return client.get("/api/auth/google/callback",
                      params={"code": "c", "state": query["state"][0]})


def count(engine, model):
    with Db(engine) as db:
        return db.scalar(select(func.count()).select_from(model))


def sign_up(client, google):
    assert come_back_from_google(client, google).headers["location"] == "/app/welcome"
    return client.post("/api/auth/register", json={"age_confirmed": True}, headers=OURS)


def test_without_settings_accounts_are_off(tmp_path, monkeypatch):
    monkeypatch.delenv("BGOPL_GOOGLE_CLIENT_ID", raising=False)
    client = TestClient(create_app(tmp_path))
    assert client.get("/api/me").json() == {"enabled": False, "user": None}
    assert client.get("/api/auth/google/login").status_code == 404


def test_nothing_is_stored_until_the_age_is_confirmed(client, google, engine):
    assert come_back_from_google(client, google).headers["location"] == "/app/welcome"
    refused = client.post("/api/auth/register", json={"age_confirmed": False}, headers=OURS)
    assert refused.status_code == 400 and count(engine, User) == 0


def test_sign_up_sign_out_and_sign_in_again(client, google, engine):
    r = sign_up(client, google)
    assert r.status_code == 204
    cookie = r.headers.get_list("set-cookie")
    assert any(c.startswith("bgopl_session=") and "HttpOnly" in c and "SameSite=lax" in c
               for c in cookie)
    token = client.cookies["bgopl_session"]
    with Db(engine) as db:
        assert db.scalar(select(Session.token_hash)) != token  # only the hash is stored
    assert client.get("/api/me").json()["user"] == {"email": "lifter@example.com",
                                                    "is_admin": False, "lifter": None}

    assert client.post("/api/auth/logout", headers=OURS).status_code == 204
    assert count(engine, Session) == 0 and client.get("/api/me").json()["user"] is None

    google.claims["email"] = "new@example.com"
    assert come_back_from_google(client, google).headers["location"] == "/app/"
    assert client.get("/api/me").json()["user"]["email"] == "new@example.com"
    assert count(engine, User) == 1


def test_expired_session_is_not_signed_in(client, google, engine):
    sign_up(client, google)
    with Db(engine) as db:
        db.execute(update(Session).values(expires_at=func.now()))
        db.commit()
    assert client.get("/api/me").json()["user"] is None


def test_posts_from_another_site_are_refused(client, google, engine):
    sign_up(client, google)
    assert client.post("/api/auth/logout").status_code == 403
    assert count(engine, Session) == 1


@pytest.mark.parametrize("claims", [{"aud": "someone-else"}, {"iss": "https://evil.example"},
                                    {"nonce": "replayed"}, {"exp": 1}])
def test_bad_id_token_is_refused(client, google, engine, claims):
    google.claims |= claims
    assert come_back_from_google(client, google).headers["location"] == "/app/welcome?error=1"
    assert client.get("/api/me").json()["user"] is None


def test_wrong_signature_and_wrong_state_are_refused(client, google):
    google.signing_key = RSAKey.generate_key(2048, {"kid": "k1"}, auto_kid=False)
    assert come_back_from_google(client, google).headers["location"] == "/app/welcome?error=1"
    r = client.get("/api/auth/google/callback", params={"code": "c", "state": "forged"})
    assert r.headers["location"] == "/app/welcome?error=1"


def test_make_admin(client, google, db_url):
    with pytest.raises(SystemExit):
        make_admin(db_url, "lifter@example.com")
    sign_up(client, google)
    make_admin(db_url, "lifter@example.com")
    assert client.get("/api/me").json()["user"]["is_admin"] is True
