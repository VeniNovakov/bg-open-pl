"""Sign-in settings. Accounts are optional: without them the site is read-only as before."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass

from fastapi import FastAPI

log = logging.getLogger(__name__)

REQUIRED = ("BGOPL_DATABASE_URL", "BGOPL_GOOGLE_CLIENT_ID", "BGOPL_GOOGLE_CLIENT_SECRET")


@dataclass(frozen=True)
class AuthSettings:
    database_url: str
    client_id: str
    client_secret: str
    base_url: str = "http://localhost:8000"  # where browsers reach the site


def settings_from_env() -> AuthSettings | None:
    values = [os.environ.get(name) for name in REQUIRED]
    if not all(values):
        missing = [name for name, value in zip(REQUIRED, values) if not value]
        if len(missing) < len(REQUIRED):
            log.warning("Sign-in is off, not set: %s", ", ".join(missing))
        return None
    base = os.environ.get("BGOPL_BASE_URL") or AuthSettings.base_url
    return AuthSettings(*values, base_url=base.rstrip("/"))


def mount_auth(app: FastAPI, settings: AuthSettings | None) -> None:
    if settings is None:
        @app.get("/api/me", tags=["accounts"])
        def api_me():
            return {"enabled": False, "user": None}
        return
    from .login import mount_login  # needs the "db" and "auth" extras
    mount_login(app, settings)
