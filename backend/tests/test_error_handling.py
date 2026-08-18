"""Regression tests for the exception envelope + CORS-on-error behaviour.

A prior bug surfaced genuine server errors to the browser as opaque network/CORS
failures, because the 500 response carried no Access-Control-Allow-Origin header.
These tests pin the fixed behaviour.
"""

from __future__ import annotations

from app.core.middleware import ExceptionEnvelopeMiddleware
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient

_ALLOWED = "http://localhost:3000"


def _build_app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[_ALLOWED],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(ExceptionEnvelopeMiddleware, allow_origins=[_ALLOWED])

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("intentional failure")

    return app


def test_unhandled_error_returns_envelope() -> None:
    client = TestClient(_build_app(), raise_server_exceptions=False)
    resp = client.get("/boom")
    assert resp.status_code == 500
    body = resp.json()
    assert body["status"] == "error"
    assert body["error"] == "internal_error"
    # The real exception message is not leaked to the client.
    assert "intentional failure" not in body["message"]


def test_error_response_carries_cors_header_for_allowed_origin() -> None:
    client = TestClient(_build_app(), raise_server_exceptions=False)
    resp = client.get("/boom", headers={"Origin": _ALLOWED})
    assert resp.status_code == 500
    assert resp.headers.get("access-control-allow-origin") == _ALLOWED


def test_error_response_omits_cors_header_for_unknown_origin() -> None:
    client = TestClient(_build_app(), raise_server_exceptions=False)
    resp = client.get("/boom", headers={"Origin": "http://evil.example"})
    assert resp.status_code == 500
    assert "access-control-allow-origin" not in resp.headers
