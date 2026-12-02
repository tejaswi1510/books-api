"""Do the Alembic migrations really build the schema the code expects?"""

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect

from app.db import Base
from tests.integration.conftest import run_alembic


def test_upgrade_head_creates_the_tables(engine):
    names = set(inspect(engine).get_table_names())
    assert {"books", "users", "alembic_version"} <= names


def test_users_table_enforces_unique_usernames(engine):
    indexes = inspect(engine).get_indexes("users")
    assert any(i["unique"] and i["column_names"] == ["username"] for i in indexes)


def test_models_and_migrations_agree(engine):
    # Catches the classic mistake: changing a model but forgetting the migration.
    with engine.connect() as conn:
        diffs = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diffs == [], f"Models changed without a migration: {diffs}"


def test_migrations_can_be_reversed_and_reapplied(engine, migrated_url):
    try:
        run_alembic(migrated_url, "downgrade", "base")
        assert "books" not in inspect(engine).get_table_names()
    finally:
        run_alembic(migrated_url, "upgrade", "head")  # always leave the schema ready
    assert "books" in inspect(engine).get_table_names()


def test_the_documented_indexes_exist(engine):
    # docs/indexes.md lists these. If someone drops one, this fails.
    inspector = inspect(engine)
    book_indexes = {i["name"] for i in inspector.get_indexes("books")}
    user_indexes = {i["name"] for i in inspector.get_indexes("users")}
    assert {
        "ix_books_title_trgm",
        "ix_books_author_trgm",
        "ix_books_price",
        "ix_books_published_year",
    } <= book_indexes
    assert "ix_users_username" in user_indexes
