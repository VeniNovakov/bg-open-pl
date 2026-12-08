"""Make a signed-up user an admin: python -m bgopl.db.make_admin you@example.com"""

from __future__ import annotations

import os
import sys

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session as Db

from .models import User


def make_admin(database_url: str, email: str) -> str:
    with Db(create_engine(database_url)) as db:
        users = db.scalars(select(User).where(User.email == email)).all()
        if len(users) != 1:
            raise SystemExit(f"{len(users)} users have that email. Sign in on the site first."
                             if not users else "More than one user has that email.")
        users[0].is_admin = True
        db.commit()
    return f"{email} is now an admin."


def main() -> None:
    url = os.environ.get("BGOPL_DATABASE_URL")
    if not url or len(sys.argv) != 2:
        raise SystemExit("Set BGOPL_DATABASE_URL and pass one email address.")
    print(make_admin(url, sys.argv[1]))


if __name__ == "__main__":
    main()
