"""Alembic migration environment.

Pulls the database URL from application settings (never hardcoded) and uses the
app's SQLAlchemy metadata as the autogenerate target. Importing app.models
registers every table on Base.metadata.
"""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.db.base import Base

# Import models package so all tables are registered on Base.metadata.
import app.models  # noqa: F401  (side-effect import)

config = context.config

# The runtime database URL comes from settings (env DATABASE_URL) and is passed
# straight to SQLAlchemy — never through Alembic's configparser, which would treat
# a URL-encoded password containing "%" (e.g. %26, %40) as interpolation syntax
# and raise "invalid interpolation syntax".

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations without a DBAPI connection (emit SQL)."""
    context.configure(
        url=settings.database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations with a live database connection."""
    connectable = create_engine(settings.database_url, poolclass=NullPool, future=True)
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
