"""Health and version endpoints.

`/health` is a shallow liveness check that never touches external services, so it
stays fast and dependency-free. `/health/ready` is a readiness check that verifies
the database and Redis are reachable.
"""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

from app import __version__
from app.core.config import settings
from app.schemas.common import ApiResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=ApiResponse[dict])
def health() -> ApiResponse[dict]:
    """Liveness probe — the process is up and serving."""
    return ApiResponse(
        message="ok",
        data={"status": "alive", "environment": settings.ninenine_env},
    )


@router.get("/health/ready", response_model=ApiResponse[dict])
def readiness() -> ApiResponse[dict]:
    """Readiness probe — checks connectivity to Postgres and Redis.

    Reports each dependency independently so partial outages are visible.
    """
    checks: dict[str, str] = {}

    # Database
    try:
        from app.db.session import get_engine

        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as exc:  # noqa: BLE001 - report, don't crash the probe
        checks["database"] = f"error: {type(exc).__name__}"

    # Redis
    try:
        import redis

        client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=2)
        client.ping()
        checks["redis"] = "ok"
    except Exception as exc:  # noqa: BLE001
        checks["redis"] = f"error: {type(exc).__name__}"

    all_ok = all(v == "ok" for v in checks.values())
    return ApiResponse(
        status="success" if all_ok else "degraded",
        message="ready" if all_ok else "one or more dependencies unavailable",
        data=checks,
    )


@router.get("/version", response_model=ApiResponse[dict])
def version() -> ApiResponse[dict]:
    """Return the running backend version."""
    return ApiResponse(message="ok", data={"name": "NineNine", "version": __version__})
