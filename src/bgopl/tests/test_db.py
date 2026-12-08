"""Needs PostgreSQL: set BGOPL_TEST_DSN. Works in a throwaway schema, so no data is touched."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

pytest.importorskip("sqlalchemy")
pytest.importorskip("alembic")

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.orm import Session as Db

from bgopl.db.models import Base, Session, User

pytestmark = pytest.mark.db


@pytest.fixture
def connection(db_url):
    engine = create_engine(db_url)
    with engine.connect() as conn:
        yield conn
    engine.dispose()


def migrate(connection, action, revision):
    config = Config(Path(__file__).resolve().parents[3] / "alembic.ini")
    config.attributes["connection"] = connection
    action(config, revision)
    connection.commit()


def test_migrations_match_the_models_and_can_be_undone(connection):
    migrate(connection, command.upgrade, "head")
    assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
    migrate(connection, command.downgrade, "base")
    assert inspect(connection).get_table_names() == ["alembic_version"]


def test_deleting_a_user_deletes_their_sessions(connection):
    migrate(connection, command.upgrade, "head")
    with Db(bind=connection) as db:
        user = User(google_sub="123", email="a@example.com")
        db.add(user)
        db.flush()
        db.add(Session(token_hash="0" * 64, user_id=user.id, expires_at=datetime.now(UTC)))
        db.flush()
        assert user.is_admin is False
        db.delete(user)
        db.flush()
        assert db.scalar(select(func.count()).select_from(Session)) == 0
