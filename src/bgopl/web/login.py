"""Google sign-in with server-side sessions.

The browser only holds a random token; the database holds its hash. A new person gets an
account only after confirming their age, so nothing about them is stored before that.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

import httpx2
from authlib.integrations.base_client import OAuthError
from authlib.integrations.starlette_client import OAuth
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from joserfc.errors import JoseError
from pydantic import BaseModel
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import Session as Db
from starlette.concurrency import run_in_threadpool
from starlette.middleware.sessions import SessionMiddleware

from ..db.models import Claim, ClaimedLifter, Session, User
from .auth import AuthSettings
from .claims import mount_claims
from .club_admin import mount_club_admin

SESSION_COOKIE = "bgopl_session"
SESSION_LIFETIME = timedelta(days=30)
DISCOVERY = "https://accounts.google.com/.well-known/openid-configuration"
ISSUERS = ["https://accounts.google.com", "accounts.google.com"]  # Google uses both
FAILED = "/app/welcome?error=1"


class RegisterIn(BaseModel):
    age_confirmed: bool


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _from_our_page(x_requested_with: str | None = Header(None)) -> None:
    """Another site cannot send this header without CORS, which is off. Stops CSRF."""
    if x_requested_with != "bgopl":
        raise HTTPException(403, "missing X-Requested-With header")


def mount_login(app: FastAPI, settings: AuthSettings,
                transport: httpx2.AsyncBaseTransport | None = None) -> None:
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    secure = settings.base_url.startswith("https://")
    redirect_uri = f"{settings.base_url}/api/auth/google/callback"

    client_kwargs: dict = {"scope": "openid email", "code_challenge_method": "S256"}
    if transport is not None:  # tests stand in for Google
        client_kwargs["transport"] = transport
    google = OAuth().register(
        "google", client_id=settings.client_id, client_secret=settings.client_secret,
        server_metadata_url=DISCOVERY, client_kwargs=client_kwargs)

    # A short-lived signed cookie that carries the state of one sign-in. Not the login session.
    app.add_middleware(
        SessionMiddleware, session_cookie="bgopl_oauth", path="/api/auth", max_age=600,
        same_site="lax", https_only=secure,
        secret_key=hmac.new(settings.client_secret.encode(), b"bgopl-oauth",
                            hashlib.sha256).hexdigest())

    def start_session(db: Db, user: User, response: Response) -> None:
        now = datetime.now(UTC)
        token = secrets.token_urlsafe(32)
        db.execute(delete(Session).where(Session.user_id == user.id, Session.expires_at <= now))
        db.add(Session(token_hash=_hash(token), user_id=user.id,
                       expires_at=now + SESSION_LIFETIME))
        db.commit()
        response.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax", secure=secure,
                            max_age=int(SESSION_LIFETIME.total_seconds()))

    def sign_in_known(sub: str, email: str, response: Response) -> bool:
        with Db(engine) as db:
            user = db.scalar(select(User).where(User.google_sub == sub))
            if user is None:
                return False
            user.email = email
            start_session(db, user, response)
            return True

    @app.get("/api/auth/google/login", include_in_schema=False)
    async def login(request: Request):
        request.session.clear()
        return await google.authorize_redirect(request, redirect_uri)

    @app.get("/api/auth/google/callback", include_in_schema=False)
    async def callback(request: Request):
        try:
            token = await google.authorize_access_token(
                request, claims_options={"iss": {"values": ISSUERS}})
            info = token["userinfo"]
            sub, email = info["sub"], info["email"]
        except (OAuthError, JoseError, httpx2.HTTPError, KeyError, ValueError):
            return RedirectResponse(FAILED, 303)
        response = RedirectResponse("/app/", 303)
        if not await run_in_threadpool(sign_in_known, sub, email, response):
            request.session["pending"] = {"sub": sub, "email": email}
            return RedirectResponse("/app/welcome", 303)
        return response

    @app.post("/api/auth/register", status_code=204, tags=["accounts"],
              dependencies=[Depends(_from_our_page)])
    def register(body: RegisterIn, request: Request, response: Response):
        pending = request.session.get("pending")
        if not pending:
            raise HTTPException(400, "sign in with Google first")
        if not body.age_confirmed:
            raise HTTPException(400, "you must be 14 or older")
        with Db(engine) as db:
            user = db.scalar(select(User).where(User.google_sub == pending["sub"]))
            if user is None:
                user = User(google_sub=pending["sub"], email=pending["email"])
                db.add(user)
                db.flush()
            start_session(db, user, response)
        request.session.clear()

    @app.post("/api/auth/logout", status_code=204, tags=["accounts"],
              dependencies=[Depends(_from_our_page)])
    def logout(request: Request, response: Response):
        token = request.cookies.get(SESSION_COOKIE)
        if token:
            with Db(engine) as db:
                db.execute(delete(Session).where(Session.token_hash == _hash(token)))
                db.commit()
        response.delete_cookie(SESSION_COOKIE, httponly=True, samesite="lax", secure=secure)

    def current_user(request: Request) -> User | None:
        token = request.cookies.get(SESSION_COOKIE)
        if not token:
            return None
        with Db(engine) as db:
            return db.scalar(select(User).join(Session, Session.user_id == User.id).where(
                Session.token_hash == _hash(token), Session.expires_at > datetime.now(UTC)))

    @app.get("/api/me", tags=["accounts"])
    def api_me(request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        user = current_user(request)
        if user is None:
            return {"enabled": True, "user": None}
        with Db(engine) as db:
            lifter = db.scalar(
                select(ClaimedLifter).join(Claim, Claim.lifter_id == ClaimedLifter.id)
                .where(Claim.user_id == user.id, Claim.status == "approved"))
        return {"enabled": True,
                "user": {"email": user.email, "is_admin": user.is_admin,
                         "lifter": lifter and {"sex": lifter.sex, "name": lifter.name}}}

    mount_claims(app, engine, current_user, _from_our_page)
    mount_club_admin(app, engine, current_user, _from_our_page)
