"""The SQL repositories against a real PostgreSQL database."""

import pytest
from sqlalchemy.exc import IntegrityError

from app.core.passwords import hash_password
from app.db import UserRow, create_session_factory
from app.repositories.csv_book_repository import CsvBookRepository
from app.repositories.sql_book_repository import SqlBookRepository
from app.repositories.user_repository import UserRepository
from app.schemas.book import BookCreate, BookUpdate
from tests.integration.conftest import ROOT, run_module


def make_book(**overrides) -> BookCreate:
    data = {
        "title": "Dune",
        "author": "Frank Herbert",
        "genre": "Science Fiction",
        "published_year": 1965,
        "price": 12.99,
        "in_stock": True,
    }
    return BookCreate(**{**data, **overrides})


@pytest.fixture
def repo(session_factory):
    return SqlBookRepository(session_factory)


# ---------------------------------------------------------------- books


def test_add_returns_the_book_with_a_database_generated_id(repo):
    book = repo.add(make_book())
    assert book.id == 1
    assert repo.add(make_book(title="Emma")).id == 2


def test_a_saved_book_can_be_read_back_exactly(repo):
    saved = repo.add(make_book(title="Les Misérables — 日本語", price=11.99))
    found = repo.get(saved.id)
    assert found is not None
    assert found.title == "Les Misérables — 日本語"  # unicode survives the round trip
    assert found.price == pytest.approx(11.99)


def test_get_unknown_id_returns_none(repo):
    assert repo.get(999) is None


def test_get_all_is_ordered_by_id(repo):
    for title in ("C", "A", "B"):
        repo.add(make_book(title=title))
    assert [b.title for b in repo.get_all()] == ["C", "A", "B"]


def test_replace_overwrites_every_field(repo):
    book = repo.add(make_book())
    updated = repo.replace(
        book.id,
        BookUpdate(**make_book(title="Dune Messiah", price=8.5, in_stock=False).model_dump()),
    )
    assert updated is not None
    assert (updated.title, updated.price, updated.in_stock) == ("Dune Messiah", 8.5, False)
    assert repo.get(book.id) == updated


def test_replace_unknown_id_returns_none(repo):
    assert repo.replace(999, BookUpdate(**make_book().model_dump())) is None


def test_delete_removes_the_row(repo):
    book = repo.add(make_book())
    assert repo.delete(book.id) is True
    assert repo.get(book.id) is None
    assert repo.delete(book.id) is False


def test_data_is_really_stored_not_just_cached(engine, repo):
    book = repo.add(make_book())
    another_connection = SqlBookRepository(create_session_factory(engine))
    assert another_connection.get(book.id) == book


def test_seed_script_loads_the_csv_and_fixes_the_id_counter(migrated_url, repo):
    run_module(migrated_url, "scripts.seed_db")
    csv_books = CsvBookRepository(ROOT / "data" / "books.csv").get_all()
    assert len(repo.get_all()) == len(csv_books)
    # The seed inserted explicit ids, so the next automatic id must come AFTER them.
    # (This is the bug we hit and fixed when we first moved to Postgres.)
    assert repo.add(make_book()).id == max(b.id for b in csv_books) + 1


def test_running_the_seed_script_twice_does_not_duplicate_data(migrated_url, repo):
    run_module(migrated_url, "scripts.seed_db")
    first_count = len(repo.get_all())
    run_module(migrated_url, "scripts.seed_db")
    assert len(repo.get_all()) == first_count


# ---------------------------------------------------------------- users


def add_user(factory, username: str, role: str = "user") -> None:
    with factory() as session:
        session.add(
            UserRow(username=username, hashed_password=hash_password("pw-12345678"), role=role)
        )
        session.commit()


def test_users_can_be_found_by_username(session_factory):
    add_user(session_factory, "alice", role="admin")
    found = UserRepository(session_factory).get_by_username("alice")
    assert found is not None
    assert found.role == "admin"
    assert found.is_active is True  # new users are active by default
    assert found.hashed_password.startswith("$argon2")  # stored as a hash, never plain text


def test_unknown_username_returns_none(session_factory):
    assert UserRepository(session_factory).get_by_username("nobody") is None


def test_the_database_itself_rejects_duplicate_usernames(session_factory):
    add_user(session_factory, "alice")
    with pytest.raises(IntegrityError):
        add_user(session_factory, "alice")
