"""Regression tests for Alembic handling of URL-encoded DATABASE_URL values.

A Supabase pooler password may contain URL-encoded characters (e.g. %26 -> &,
%40 -> @). Alembic previously routed DATABASE_URL through configparser, which
treated "%" as interpolation syntax and raised "invalid interpolation syntax"
during `alembic upgrade head`. env.py now passes the URL straight to SQLAlchemy.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy.engine import make_url

_BACKEND_DIR = Path(__file__).resolve().parents[1]
# postgres URL whose password is "p@ss&word" URL-encoded (%40=@, %26=&).
_ENCODED_URL = (
    "postgresql+psycopg://postgres.projref:p%40ss%26word"
    "@aws-0-region.pooler.supabase.com:6543/postgres"
)


def test_encoded_password_decodes_correctly() -> None:
    url = make_url(_ENCODED_URL)
    assert url.password == "p@ss&word"
    assert url.host == "aws-0-region.pooler.supabase.com"
    assert url.port == 6543


def test_alembic_upgrade_head_offline_with_encoded_password() -> None:
    """Runs the real failing command; offline mode renders SQL without a DB."""
    env = os.environ.copy()
    env["DATABASE_URL"] = _ENCODED_URL
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
        cwd=str(_BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    combined = (result.stdout + result.stderr).lower()
    assert "invalid interpolation" not in combined, combined
    assert result.returncode == 0, result.stderr
    # The migrations rendered — confirming env.py imported and ran cleanly.
    assert "create table users" in combined
