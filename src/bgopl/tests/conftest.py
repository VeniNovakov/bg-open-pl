import os
import uuid

import pytest


@pytest.fixture
def db_url():
    """A throwaway schema in the BGOPL_TEST_DSN database, so no real data is touched."""
    dsn = os.environ.get("BGOPL_TEST_DSN")
    if not dsn:
        pytest.skip("BGOPL_TEST_DSN is not set")
    from sqlalchemy import create_engine, make_url, text

    schema = f"test_{uuid.uuid4().hex}"
    engine = create_engine(dsn)
    with engine.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
    url = make_url(dsn).update_query_dict({"options": f"-csearch_path={schema}"})
    try:
        yield url.render_as_string(hide_password=False)
    finally:
        with engine.begin() as conn:
            conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        engine.dispose()
