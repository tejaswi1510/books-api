"""Tests for liveness, readiness and security headers."""

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.deps import get_readiness_checks
from app.core.config import Settings
from app.core.readiness import check_data_file, check_database, run_checks
from tests.conftest import _build_app


def _ok():
    return True


def _down():
    raise RuntimeError("could not connect to server at db.internal password=hunter2")


def with_checks(client, checks):
    client.app.dependency_overrides[get_readiness_checks] = lambda: checks


# ---------------------------------------------------------------- /health (liveness)


def test_health_is_ok(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_health_stays_ok_even_when_a_dependency_is_down(client):
    # Liveness must not depend on the database, or a DB outage would make
    # the platform restart a perfectly healthy app in a loop.
    with_checks(client, {"database": _down})
    assert client.get("/health").status_code == 200


# ---------------------------------------------------------------- /ready (readiness)


def test_ready_returns_200_when_all_checks_pass(client):
    with_checks(client, {"database": _ok})
    resp = client.get("/ready")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ready", "checks": {"database": "ok"}}
    assert resp.headers["cache-control"] == "no-store"


def test_ready_returns_503_when_a_check_fails(client):
    with_checks(client, {"database": _down})
    resp = client.get("/ready")
    assert resp.status_code == 503
    assert resp.json() == {"status": "not_ready", "checks": {"database": "failed"}}


def test_ready_never_leaks_error_details(client):
    with_checks(client, {"database": _down})
    body = client.get("/ready").text
    assert "hunter2" not in body
    assert "db.internal" not in body


def test_one_failing_check_makes_the_whole_service_not_ready(client):
    with_checks(client, {"database": _ok, "cache": _down})
    resp = client.get("/ready")
    assert resp.status_code == 503
    assert resp.json()["checks"] == {"database": "ok", "cache": "failed"}


def test_ready_needs_no_login(auth_client):
    with_checks(auth_client, {"database": _ok})
    assert auth_client.get("/ready").status_code == 200


# ---------------------------------------------------------------- the check functions


def test_run_checks_turns_exceptions_into_failed():
    assert run_checks({"x": _down}) == {"x": "failed"}
    assert run_checks({"x": _ok}) == {"x": "ok"}
    assert run_checks({"x": lambda: False}) == {"x": "failed"}


def test_check_database_succeeds_against_a_working_database():
    factory = sessionmaker(create_engine("sqlite://"))  # in-memory, no server needed
    assert check_database(factory) is True


def test_check_database_raises_when_the_database_is_unreachable():
    def broken_factory():
        raise ConnectionError("no route to host")

    assert run_checks({"database": lambda: check_database(broken_factory)}) == {
        "database": "failed"
    }


def test_check_data_file(tmp_path):
    existing = tmp_path / "books.csv"
    existing.write_text("id,title\n")
    assert check_data_file(existing) is True
    assert run_checks({"data_file": lambda: check_data_file(tmp_path / "missing.csv")}) == {
        "data_file": "failed"
    }


# ---------------------------------------------------------------- security headers


def test_security_headers_are_on_every_response(client):
    resp = client.get("/health")
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["referrer-policy"] == "no-referrer"
    assert "camera=()" in resp.headers["permissions-policy"]


def test_json_api_responses_get_a_strict_content_security_policy(client):
    resp = client.get("/api/v1/books")
    assert resp.headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"


def test_swagger_page_is_exempt_from_the_csp_so_it_still_works(client):
    resp = client.get("/docs")
    assert resp.status_code == 200
    assert "content-security-policy" not in resp.headers
    assert resp.headers["x-content-type-options"] == "nosniff"  # other headers still apply


def test_error_responses_also_get_security_headers(client):
    resp = client.get("/api/v1/books/999999")
    assert resp.status_code == 404
    assert resp.headers["x-content-type-options"] == "nosniff"


def test_hsts_is_off_in_development(client):
    assert "strict-transport-security" not in client.get("/health").headers


def test_hsts_is_on_in_production(monkeypatch, tmp_path):
    settings = Settings(
        _env_file=None,
        environment="production",
        jwt_secret_key="x" * 40,
        database_url="postgresql+psycopg://u:p@localhost:5433/books",
        cors_origins="https://app.example.com",
    )
    monkeypatch.setattr("app.main.get_settings", lambda: settings)
    with TestClient(_build_app(tmp_path)) as prod_client:
        resp = prod_client.get("/health")
    assert resp.headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"
