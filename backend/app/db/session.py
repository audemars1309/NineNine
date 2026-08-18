"""Database engine and session management.

The engine is created lazily on first use so that importing the app (for tests,
tooling, or type-checking) never requires a reachable database. FastAPI routes
obtain a session via the `get_db` dependency.
"""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    """Return the process-wide SQLAlchemy engine, creating it on first call."""
    global _engine
    if _engine is None:
        url = settings.database_url
        kwargs: dict = {"pool_pre_ping": True, "future": True}
        if url.startswith("sqlite"):
            # SQLite (used by the test suite): allow cross-thread use so
            # background-task/WebSocket-worker sessions can run concurrently with
            # request sessions. In-memory DBs need a single shared connection
            # (StaticPool); file-based DBs use the normal per-connection pool so
            # each thread gets its own connection (mirrors Postgres pooling and
            # avoids single-connection contention).
            kwargs.pop("pool_pre_ping")
            kwargs["connect_args"] = {"check_same_thread": False}
            if ":memory:" in url:
                from sqlalchemy.pool import StaticPool

                kwargs["poolclass"] = StaticPool
        _engine = create_engine(url, **kwargs)

        if url.startswith("sqlite"):
            # SQLite disables foreign-key enforcement by default; enable it so
            # ON DELETE CASCADE behaves like Postgres during tests.
            from sqlalchemy import event

            @event.listens_for(_engine, "connect")
            def _enable_sqlite_fk(dbapi_conn, _record):
                cursor = dbapi_conn.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return the process-wide session factory bound to the engine."""
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(
            bind=get_engine(),
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _SessionLocal


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session with commit/rollback handling.

    Commits on success, rolls back on exception, and always closes the session.
    """
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
