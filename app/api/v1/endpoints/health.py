from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel

from app.api.deps import get_readiness_checks
from app.core.config import get_settings
from app.core.readiness import Check, run_checks

router = APIRouter(tags=["Health"])


class HealthResponse(BaseModel):
    status: str
    version: str
    environment: str


class ReadyResponse(BaseModel):
    status: str  # "ready" or "not_ready"
    checks: dict[str, str]  # e.g. {"database": "ok"}


@router.get("/health", response_model=HealthResponse, summary="Liveness check")
def health() -> HealthResponse:
    """Is the process alive? Deliberately touches nothing else, so it stays fast and reliable."""
    settings = get_settings()
    return HealthResponse(
        status="ok", version=settings.app_version, environment=settings.environment
    )


@router.get(
    "/ready",
    response_model=ReadyResponse,
    responses={503: {"model": ReadyResponse, "description": "A dependency is not working"}},
    summary="Readiness check",
)
def ready(
    response: Response,
    checks: Annotated[dict[str, Check], Depends(get_readiness_checks)],
) -> ReadyResponse:
    """Can this instance serve traffic? Checks the database (or the CSV file in CSV mode)."""
    results = run_checks(checks)
    healthy = all(status == "ok" for status in results.values())
    if not healthy:
        response.status_code = 503
    response.headers["Cache-Control"] = "no-store"  # a stale "ready" would be dangerous
    return ReadyResponse(status="ready" if healthy else "not_ready", checks=results)
