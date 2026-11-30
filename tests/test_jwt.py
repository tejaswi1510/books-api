"""Tests for JWT login, the current-user guard and role checks.

No real database is used: a tiny in-memory user repository stands in for Postgres,
and the app is given a known test secret so tokens can be created and forged here.
"""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import jwt
import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_llm_client, get_user_repository
from app.core.config import Settings, get_settings
from app.core.passwords import hash_password, verify_password
from tests.conftest import TEST_API_KEY, _build_app
from tests.fakes import FakeLLM

LOGIN = "/api/v1/auth/login"
ME = "/api/v1/auth/me"
BOOKS = "/api/v1/books"
ASK = "/api/v1/assistant/ask"

SECRET = "test-secret-key-for-unit-tests-only-0123456789"
SETTINGS = Settings(api_keys=TEST_API_KEY, jwt_secret_key=SECRET, access_token_expire_minutes=30)
NEW_BOOK = {
    "title": "A Wizard of Earthsea",
    "author": "Ursula K. Le Guin",
    "genre": "Fantasy",
    "published_year": 1968,
    "price": 9.99,
    "in_stock": True,
}


def _user(id_, username, password, role="user", is_active=True):
    return SimpleNamespace(
        id=id_,
        username=username,
        hashed_password=hash_password(password),
        role=role,
        is_active=is_active,
    )


class FakeUserRepository:
    """Same interface as UserRepository, but backed by a dict."""

    def __init__(self, users):
        self._users = {u.username: u for u in users}

    def get_by_username(self, username):
        return self._users.get(username)


@pytest.fixture
def jwt_client(tmp_path):
    app = _build_app(tmp_path)
    app.dependency_overrides[get_settings] = lambda: SETTINGS
    app.dependency_overrides[get_user_repository] = lambda: FakeUserRepository(
        [
            _user(1, "alice", "alice-password", role="user"),
            _user(2, "boss", "boss-password", role="admin"),
            _user(3, "gone", "gone-password", is_active=False),
        ]
    )
    with TestClient(app) as client:
        yield client


def login(client, username, password):
    # The login form is form-encoded (not JSON), which is what Swagger's Authorize sends.
    return client.post(LOGIN, data={"username": username, "password": password})


def auth_header(client, username, password):
    token = login(client, username, password).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


USER = ("alice", "alice-password")
ADMIN = ("boss", "boss-password")


# ---------------------------------------------------------------- login


def test_login_success_returns_a_bearer_token(jwt_client):
    resp = login(jwt_client, *USER)
    assert resp.status_code == 200
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 30 * 60
    assert body["access_token"]


def test_token_holds_user_role_and_expiry_but_never_the_password(jwt_client):
    token = login(jwt_client, *USER).json()["access_token"]
    claims = jwt.decode(token, SECRET, algorithms=["HS256"])
    assert claims["sub"] == "alice"
    assert claims["role"] == "user"
    assert "exp" in claims
    assert "password" not in str(claims).lower()


def test_wrong_password_returns_401(jwt_client):
    resp = login(jwt_client, "alice", "wrong-password")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthorized"
    assert resp.headers["www-authenticate"] == "Bearer"


def test_unknown_user_gets_the_same_answer_as_a_wrong_password(jwt_client):
    wrong_password = login(jwt_client, "alice", "wrong-password")
    unknown_user = login(jwt_client, "nobody", "whatever-123")
    assert unknown_user.status_code == wrong_password.status_code == 401
    # Identical bodies: an attacker cannot tell which usernames exist.
    assert unknown_user.json() == wrong_password.json()


def test_deactivated_user_cannot_log_in(jwt_client):
    assert login(jwt_client, "gone", "gone-password").status_code == 401


def test_login_fails_closed_when_no_secret_is_configured(jwt_client):
    jwt_client.app.dependency_overrides[get_settings] = lambda: Settings(
        api_keys=TEST_API_KEY, jwt_secret_key=None
    )
    resp = login(jwt_client, *USER)
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "auth_not_configured"


# ---------------------------------------------------------------- /auth/me


def test_me_returns_the_logged_in_user(jwt_client):
    resp = jwt_client.get(ME, headers=auth_header(jwt_client, *ADMIN))
    assert resp.status_code == 200
    assert resp.json() == {"username": "boss", "role": "admin", "authenticated_via": "jwt"}


def test_me_without_a_token_returns_401(jwt_client):
    resp = jwt_client.get(ME)
    assert resp.status_code == 401
    assert resp.headers["www-authenticate"] == "Bearer"


def test_garbage_token_returns_401(jwt_client):
    resp = jwt_client.get(ME, headers={"Authorization": "Bearer not.a.token"})
    assert resp.status_code == 401


def test_token_signed_with_another_secret_is_rejected(jwt_client):
    forged = jwt.encode(
        {"sub": "boss", "role": "admin", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        "attacker-secret-key-that-is-long-enough-123",
        algorithm="HS256",
    )
    resp = jwt_client.get(ME, headers={"Authorization": f"Bearer {forged}"})
    assert resp.status_code == 401


def test_expired_token_is_rejected_with_a_clear_message(jwt_client):
    expired = jwt.encode(
        {"sub": "alice", "role": "user", "exp": datetime.now(timezone.utc) - timedelta(seconds=10)},
        SECRET,
        algorithm="HS256",
    )
    resp = jwt_client.get(ME, headers={"Authorization": f"Bearer {expired}"})
    assert resp.status_code == 401
    assert "expired" in resp.json()["error"]["message"].lower()


def test_unsigned_alg_none_token_is_rejected(jwt_client):
    # Classic attack: claim to be admin and send a token with no signature at all.
    unsigned = jwt.encode(
        {"sub": "boss", "role": "admin", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        key=None,
        algorithm="none",
    )
    resp = jwt_client.get(ME, headers={"Authorization": f"Bearer {unsigned}"})
    assert resp.status_code == 401


def test_token_without_expiry_is_rejected(jwt_client):
    no_exp = jwt.encode({"sub": "alice", "role": "user"}, SECRET, algorithm="HS256")
    resp = jwt_client.get(ME, headers={"Authorization": f"Bearer {no_exp}"})
    assert resp.status_code == 401


# ---------------------------------------------------------------- roles (401 vs 403)


def test_reading_books_needs_no_login(jwt_client):
    assert jwt_client.get(BOOKS).status_code == 200


def test_user_can_create_a_book(jwt_client):
    resp = jwt_client.post(BOOKS, json=NEW_BOOK, headers=auth_header(jwt_client, *USER))
    assert resp.status_code == 201


def test_user_cannot_delete_a_book_gets_403(jwt_client):
    resp = jwt_client.delete(f"{BOOKS}/1", headers=auth_header(jwt_client, *USER))
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "forbidden"
    assert jwt_client.get(f"{BOOKS}/1").status_code == 200  # the book is still there


def test_admin_can_delete_a_book(jwt_client):
    resp = jwt_client.delete(f"{BOOKS}/1", headers=auth_header(jwt_client, *ADMIN))
    assert resp.status_code == 204
    assert jwt_client.get(f"{BOOKS}/1").status_code == 404


def test_delete_without_any_login_is_401_not_403(jwt_client):
    assert jwt_client.delete(f"{BOOKS}/1").status_code == 401


def test_api_key_still_works_for_machine_clients(jwt_client):
    resp = jwt_client.delete(f"{BOOKS}/1", headers={"X-API-Key": TEST_API_KEY})
    assert resp.status_code == 204


def test_ai_endpoint_accepts_a_logged_in_user(jwt_client):
    jwt_client.app.dependency_overrides[get_llm_client] = lambda: FakeLLM()
    resp = jwt_client.post(
        ASK, json={"question": "How much is Dune?"}, headers=auth_header(jwt_client, *USER)
    )
    assert resp.status_code == 200


# ---------------------------------------------------------------- password hashing


def test_password_is_hashed_not_stored_as_plain_text():
    hashed = hash_password("my-secret-password")
    assert hashed != "my-secret-password"
    assert "my-secret-password" not in hashed
    assert hashed.startswith("$argon2")


def test_same_password_gets_a_different_hash_each_time_because_of_the_salt():
    assert hash_password("same-password") != hash_password("same-password")


def test_verify_password_accepts_right_and_rejects_wrong():
    hashed = hash_password("right-password")
    assert verify_password("right-password", hashed) is True
    assert verify_password("wrong-password", hashed) is False
