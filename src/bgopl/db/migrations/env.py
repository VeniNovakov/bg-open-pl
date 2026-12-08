"""Alembic environment. Tests pass an open connection in config.attributes["connection"]."""

import os

from alembic import context
from sqlalchemy import create_engine

from bgopl.db.models import Base


def run(connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


given = context.config.attributes.get("connection")
if given is not None:
    run(given)
else:
    url = os.environ.get("BGOPL_DATABASE_URL")
    if not url:
        raise SystemExit("Set BGOPL_DATABASE_URL (see .env.example).")
    with create_engine(url).connect() as connection:
        run(connection)
