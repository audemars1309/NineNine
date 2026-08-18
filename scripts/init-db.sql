-- Bootstrap script executed once on first Postgres container init.
-- Alembic migrations manage all tables; this only guarantees the pgvector
-- extension is available so vector-typed columns can be created later.
CREATE EXTENSION IF NOT EXISTS vector;
