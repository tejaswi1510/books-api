"""Tests for environment-based config (fail-fast rules) and CORS."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from tests.conftest import _build_app

ALLOWED = "http://localhost:5173"
OTHER = "https://evil.example.com"
GOOD_SECRET = "x" * 40
DB_URL = "postgresql+psycopg://user:pass@localhost:5433/books"


def make_settings(**overrides) -> Settings:
    """Settings that ignore the real .env, so tests behave the same on every machine."""
    return Settings(_env_file=None, **overrides)


@pytest.fixture
def cors_client(monkeypatch, tmp_path):
    """An app whose CORS settings are known, no matter what is in .env.
    _build_app also swaps in a temporary CSV store, so no real database is touched."""
    settings = make_settings(cors_origins=f"{ALLOWED}, https://app.example.com")
    monkeypatch.setattr("app.main.get_settings", lambda: settings)
    with TestClient(_build_app(tmp_path)) as client:
        yield client


# ---------------------------------------------------------------- CORS behaviour


def test_preflight_from_allowed_origin_is_approved(cors_client):
    resp = cors_client.options(
        "/api/v1/books",
        headers={
            "Origin": ALLOWED,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert resp.status_code == 200
    assert resp.headers["access-control-allow-origin"] == ALLOWED
    assert "POST" in resp.headers["access-control-allow-methods"]
    assert "authorization" in resp.headers["access-control-allow-headers"].lower()


def test_preflight_from_unknown_origin_is_refused(cors_client):
    resp = cors_client.options(
        "/api/v1/books",
        headers={"Origin": OTHER, "Access-Control-Request-Method": "POST"},
    )
    assert resp.status_code == 400
    assert "access-control-allow-origin" not in resp.headers


def test_normal_request_from_allowed_origin_gets_cors_headers(cors_client):
    resp = cors_client.get("/api/v1/books", headers={"Origin": ALLOWED})
    assert resp.status_code == 200
    assert resp.headers["access-control-allow-origin"] == ALLOWED
    # Lets the front end's JavaScript read the request ID for bug reports.
    assert "x-request-id" in resp.headers["access-control-expose-headers"].lower()


def test_unknown_origin_gets_no_cors_headers(cors_client):
    resp = cors_client.get("/api/v1/books", headers={"Origin": OTHER})
    assert "access-control-allow-origin" not in resp.headers


def test_request_without_origin_is_unaffected(cors_client):
    resp = cors_client.get("/api/v1/books")
    assert resp.status_code == 200
    assert "access-control-allow-origin" not in resp.headers


def test_error_responses_also_carry_cors_headers(cors_client):
    # Otherwise the browser hides the real 401 and the front end sees a vague network error.
    book = {"title": "T", "author": "A", "genre": "G", "published_year": 2000, "price": 1.0}
    resp = cors_client.post("/api/v1/books", json=book, headers={"Origin": ALLOWED})
    assert resp.status_code == 401
    assert resp.headers["access-control-allow-origin"] == ALLOWED


def test_every_response_has_a_request_id_even_a_preflight(cors_client):
    resp = cors_client.options(
        "/api/v1/books",
        headers={"Origin": ALLOWED, "Access-Control-Request-Method": "GET"},
    )
    assert resp.headers.get("x-request-id")


# ---------------------------------------------------------------- config parsing


def test_origin_list_ignores_spaces_and_empty_items():
    s = make_settings(cors_origins=" http://a.com , ,http://b.com,")
    assert s.cors_origin_list == ["http://a.com", "http://b.com"]


def test_defaults_are_safe_for_local_development():
    s = make_settings()
    assert s.environment == "development"
    assert "*" not in s.cors_origin_list
    assert s.cors_allow_credentials is False


def test_unknown_environment_name_is_rejected():
    with pytest.raises(ValidationError):
        make_settings(environment="prod")  # typo: must be exactly "production"


# ---------------------------------------------------------------- fail-fast rules


def test_valid_production_settings_are_accepted():
    s = make_settings(
        environment="production",
        jwt_secret_key=GOOD_SECRET,
        database_url=DB_URL,
        cors_origins="https://app.example.com",
    )
    assert s.environment == "production"


def test_production_without_a_jwt_secret_refuses_to_start():
    with pytest.raises(ValidationError, match="APP_JWT_SECRET_KEY is required"):
        make_settings(environment="production", database_url=DB_URL, cors_origins="https://a.com")


def test_production_without_a_database_refuses_to_start():
    with pytest.raises(ValidationError, match="APP_DATABASE_URL is required"):
        make_settings(
            environment="production", jwt_secret_key=GOOD_SECRET, cors_origins="https://a.com"
        )


def test_production_with_wildcard_cors_refuses_to_start():
    with pytest.raises(ValidationError, match="not .\\*."):
        make_settings(
            environment="production",
            jwt_secret_key=GOOD_SECRET,
            database_url=DB_URL,
            cors_origins="*",
        )


def test_wildcard_with_credentials_is_never_allowed():
    with pytest.raises(ValidationError, match="credentials"):
        make_settings(cors_origins="*", cors_allow_credentials=True)


def test_short_jwt_secret_is_rejected_in_every_environment():
    with pytest.raises(ValidationError, match="at least 32"):
        make_settings(jwt_secret_key="too-short")


def test_all_production_problems_are_reported_together():
    with pytest.raises(ValidationError) as err:
        make_settings(environment="production", cors_origins="*")
    message = str(err.value)
    assert "APP_JWT_SECRET_KEY" in message
    assert "APP_DATABASE_URL" in message
