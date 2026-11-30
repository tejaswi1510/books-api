"""The whole API (HTTP -> auth -> service -> repository) on a real PostgreSQL database."""

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_book_repository, get_readiness_checks, get_user_repository
from app.core.config import Settings, get_settings
from app.core.passwords import hash_password
from app.core.readiness import check_database
from app.db import UserRow, create_db_engine, create_session_factory
from app.repositories.sql_book_repository import SqlBookRepository
from app.repositories.user_repository import UserRepository
from app.schemas.book import BookCreate
from tests.conftest import _build_app

SECRET = "integration-test-secret-key-0123456789-abcdef"
SETTINGS = Settings(_env_file=None, jwt_secret_key=SECRET)
BOOKS = "/api/v1/books"
NEW_BOOK = {
    "title": "Dune",
    "author": "Frank Herbert",
    "genre": "Science Fiction",
    "published_year": 1965,
    "price": 12.99,
    "in_stock": True,
}


@pytest.fixture
def pg_client(tmp_path, session_factory):
    app = _build_app(tmp_path)
    app.dependency_overrides[get_settings] = lambda: SETTINGS
    app.dependency_overrides[get_book_repository] = lambda: SqlBookRepository(session_factory)
    app.dependency_overrides[get_user_repository] = lambda: UserRepository(session_factory)
    app.dependency_overrides[get_readiness_checks] = lambda: {
        "database": lambda: check_database(session_factory)
    }
    with TestClient(app) as client:
        yield client


def add_user(factory, username: str, role: str) -> None:
    with factory() as session:
        session.add(
            UserRow(username=username, hashed_password=hash_password("pw-12345678"), role=role)
        )
        session.commit()


def login(client, username: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", data={"username": username, "password": "pw-12345678"})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_admin_can_log_in_and_manage_a_book_end_to_end(pg_client, session_factory):
    add_user(session_factory, "boss", "admin")
    headers = login(pg_client, "boss")

    created = pg_client.post(BOOKS, json=NEW_BOOK, headers=headers)
    assert created.status_code == 201
    book_id = created.json()["id"]

    assert pg_client.get(f"{BOOKS}/{book_id}").json()["title"] == "Dune"  # reading is public

    patched = pg_client.patch(f"{BOOKS}/{book_id}", json={"price": 7.5}, headers=headers)
    assert patched.status_code == 200
    assert patched.json()["price"] == 7.5

    assert pg_client.delete(f"{BOOKS}/{book_id}", headers=headers).status_code == 204
    assert pg_client.get(f"{BOOKS}/{book_id}").status_code == 404


def test_a_regular_user_gets_403_on_delete_and_the_row_survives(pg_client, session_factory):
    add_user(session_factory, "alice", "user")
    headers = login(pg_client, "alice")
    book_id = pg_client.post(BOOKS, json=NEW_BOOK, headers=headers).json()["id"]

    assert pg_client.delete(f"{BOOKS}/{book_id}", headers=headers).status_code == 403
    assert SqlBookRepository(session_factory).get(book_id) is not None  # still in the database


def test_listing_reflects_what_is_in_the_database(pg_client, session_factory):
    repo = SqlBookRepository(session_factory)
    for title in ("A", "B", "C"):
        repo.add(BookCreate(**{**NEW_BOOK, "title": title}))
    body = pg_client.get(BOOKS).json()
    assert body["total"] == 3
    assert sorted(item["title"] for item in body["items"]) == ["A", "B", "C"]


def test_ready_is_200_with_a_working_database(pg_client):
    resp = pg_client.get("/ready")
    assert resp.status_code == 200
    assert resp.json()["checks"] == {"database": "ok"}


def test_ready_is_503_when_the_database_is_unreachable(pg_client):
    # Port 1 refuses connections instantly, so this does not wait for a timeout.
    dead = create_session_factory(create_db_engine("postgresql+psycopg://x:y@127.0.0.1:1/none"))
    pg_client.app.dependency_overrides[get_readiness_checks] = lambda: {
        "database": lambda: check_database(dead)
    }
    resp = pg_client.get("/ready")
    assert resp.status_code == 503
    assert resp.json()["checks"] == {"database": "failed"}
