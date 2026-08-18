"""Shared pytest fixtures.

The whole app runs against one file-backed SQLite database during tests (not a
per-request in-memory DB) so that background-task sessions — which open their own
session via the app's session factory — hit the SAME database as request
sessions. Phase 2 models store embeddings as JSON on SQLite (see EmbeddingVector),
so the full ingestion pipeline is exercised offline; pgvector similarity search
(Phase 3) is the only part that requires Postgres.

Environment is configured BEFORE importing any app module so the cached settings
singleton picks up the test database and the deterministic 'fake' embedding
provider.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Generator
from pathlib import Path

# --- Configure the test environment before importing the app ---------------- #
_TMP = Path(tempfile.mkdtemp(prefix="ninenine_test_"))
_DB_PATH = _TMP / "test.db"
os.environ["NINENINE_ENV"] = "test"
os.environ["DATABASE_URL"] = f"sqlite+pysqlite:///{_DB_PATH.as_posix()}"
os.environ["EMBEDDING_PROVIDER"] = "fake"
os.environ["LLM_PROVIDER"] = "fake"  # deterministic offline LLM for tests
os.environ["EMBEDDING_DIM"] = "384"  # smaller vectors keep the test DB light
os.environ["STORAGE_BACKEND"] = "memory"  # ephemeral object storage for tests
os.environ["MAX_UPLOAD_SIZE_MB"] = "1"  # keep the oversized-upload test cheap
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key")

import pytest  # noqa: E402
from app import models as _models  # noqa: F401,E402  (register models on metadata)
from app.db.base import Base  # noqa: E402
from app.db.session import get_engine, get_session_factory  # noqa: E402
from app.main import app  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_database() -> Generator[None, None, None]:
    """Fresh schema, empty semantic cache, and empty object storage per test."""
    from app.services.cache.factory import reset_semantic_cache
    from app.services.storage import reset_file_storage

    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    reset_semantic_cache()
    reset_file_storage()
    try:
        yield
    finally:
        Base.metadata.drop_all(bind=engine)
        reset_semantic_cache()
        reset_file_storage()


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """A session for direct DB assertions in tests."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    """TestClient bound to the app. Background tasks run after each request."""
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def make_auth(client: TestClient):
    """Factory: register+login a user, returning their Authorization header.

    Distinct emails yield distinct users, enabling cross-user authorization tests.
    """
    counter = {"n": 0}

    def _make(email: str | None = None, password: str = "password123") -> dict[str, str]:
        if email is None:
            counter["n"] += 1
            email = f"user{counter['n']}@ninenine.dev"
        client.post(
            "/api/v1/auth/register", json={"email": email, "password": password}
        )
        resp = client.post(
            "/api/v1/auth/login", json={"email": email, "password": password}
        )
        token = resp.json()["data"]["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return _make
