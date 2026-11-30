"""Fixtures for tests that need a REAL PostgreSQL database.

These tests use a separate database (its name must contain "test") that is wiped
and rebuilt from the Alembic migrations at the start of every run. They are
skipped automatically when TEST_DATABASE_URL is not set.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from dotenv import dotenv_values
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.db import create_db_engine, create_session_factory

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def pytest_collection_modifyitems(items):
    """Tag everything in this folder as 'integration', so `-m "not integration"` skips it."""
    for item in items:
        if HERE in item.path.parents:
            item.add_marker(pytest.mark.integration)


def _test_database_url() -> str | None:
    return os.environ.get("TEST_DATABASE_URL") or dotenv_values(ROOT / ".env").get(
        "TEST_DATABASE_URL"
    )


def run_module(url: str, *command: str) -> None:
    """Run `python -m <command>` in a separate process, pointed at the test database.
    A separate process behaves exactly like running the command in a terminal."""
    result = subprocess.run(
        [sys.executable, "-m", *command],
        cwd=ROOT,
        env={**os.environ, "APP_DATABASE_URL": url},
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"`python -m {' '.join(command)}` failed:\n{result.stderr}")


def run_alembic(url: str, *args: str) -> None:
    run_module(url, "alembic", *args)


@pytest.fixture(scope="session")
def pg_url() -> str:
    url = _test_database_url()
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set, so the Postgres tests are skipped")
    database = make_url(url).database or ""
    # Safety net: these tests DROP everything, so never let them near real data.
    if "test" not in database:
        pytest.fail(
            f"Refusing to run: database '{database}' does not look like a test database "
            "(its name must contain 'test')."
        )
    return url


@pytest.fixture(scope="session")
def migrated_url(pg_url: str) -> str:
    """Wipe the test database, then build the schema the same way production does."""
    engine = create_db_engine(pg_url)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    engine.dispose()
    run_alembic(pg_url, "upgrade", "head")
    return pg_url


@pytest.fixture
def engine(migrated_url: str):
    """A connection to the migrated test database with every table emptied first."""
    eng = create_db_engine(migrated_url)
    with eng.begin() as conn:
        conn.execute(text("TRUNCATE books, users RESTART IDENTITY CASCADE"))
    yield eng
    eng.dispose()


@pytest.fixture
def session_factory(engine):
    return create_session_factory(engine)
