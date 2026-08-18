"""Application configuration.

All runtime settings are loaded from environment variables (and the repo-root
`.env` file during local development) into a single, validated Settings object.
Nothing in the codebase should read os.environ directly — import `settings`.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Repo root is two levels up from this file: backend/app/core/config.py -> NineNine/
_REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Validated application settings.

    Values come from process environment first, then the root .env file.
    """

    model_config = SettingsConfigDict(
        env_file=str(_REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ---- Environment ----
    ninenine_env: str = Field(default="development")
    log_level: str = Field(default="INFO")

    # ---- Database ----
    # Default points at the docker-compose Postgres; overridden by .env in practice.
    database_url: str = Field(
        default="postgresql+psycopg://ninenine:ninenine_dev_password_change_me@localhost:5432/ninenine"
    )

    # ---- Redis ----
    redis_url: str = Field(default="redis://localhost:6379/0")

    # ---- Security ----
    jwt_secret_key: str = Field(default="change_me_to_a_long_random_secret")
    jwt_algorithm: str = Field(default="HS256")
    access_token_expire_minutes: int = Field(default=1440)

    # ---- CORS ----
    cors_origins: str = Field(default="http://localhost:3000")

    # ---- LLM / embeddings ----
    openai_api_key: str = Field(default="")
    # Provider abstraction: "openai" for real embeddings, "fake" for a
    # deterministic offline provider used by the test suite and local dev
    # without a key. Never silently falls back to fake in production.
    embedding_provider: str = Field(default="openai")
    embedding_model: str = Field(default="text-embedding-3-small")
    embedding_dim: int = Field(default=1536)
    # How many texts to send to the embedding API per request.
    embedding_batch_size: int = Field(default=64)

    # ---- Document ingestion ----
    max_upload_size_mb: int = Field(default=25)
    # Character-based chunking. Deliberately configurable; see ChunkingService
    # for the rationale behind the defaults.
    chunk_size: int = Field(default=1000)
    chunk_overlap: int = Field(default=150)

    # ---- Object storage (original document files) ----
    # "supabase" persists files in a private Supabase Storage bucket (production,
    # survives Render restarts); "memory" is an ephemeral backend for tests /
    # offline dev. Never stored permanently on the Render filesystem.
    storage_backend: str = Field(default="memory")
    supabase_url: str = Field(default="")
    # Service-role key — backend-only, never exposed to the frontend.
    supabase_service_role_key: str = Field(default="")
    supabase_storage_bucket: str = Field(default="documents")

    # ---- LLM generation ----
    # Global override: "fake" forces the deterministic offline provider for every
    # model (tests / no-key dev). Otherwise each model's own provider is used, so
    # this is NOT the sole provider selector anymore — the model registry is.
    llm_provider: str = Field(default="openai")
    llm_temperature: float = Field(default=0.2)
    llm_max_output_tokens: int = Field(default=700)

    # ---- Local / OpenAI-compatible inference (optional) ----
    # Used by models whose provider is "local"/"openai_compatible" and that don't
    # specify their own endpoint. Points at any OpenAI-compatible server
    # (Ollama `/v1`, LM Studio, vLLM, ...). No model is downloaded automatically.
    local_llm_base_url: str = Field(default="http://localhost:11434/v1")
    local_llm_api_key: str = Field(default="not-needed")

    # ---- Budget defaults (seed values for a user's budget row) ----
    daily_budget_usd: float = Field(default=1.0)
    monthly_budget_usd: float = Field(default=20.0)
    max_latency_ms: int = Field(default=10000)

    # ---- Retrieval / RAG pipeline ----
    retrieval_candidates: int = Field(default=20)  # initial hybrid candidate pool
    rerank_top_k: int = Field(default=8)  # kept after reranking
    min_retrieval_depth: int = Field(default=2)
    max_retrieval_depth: int = Field(default=8)
    compression_enabled: bool = Field(default=True)

    # ---- Semantic cache ----
    cache_enabled: bool = Field(default=True)
    cache_similarity_threshold: float = Field(default=0.93)

    # ---- Quality / routing / escalation ----
    grounding_threshold: float = Field(default=0.6)  # min grounding to accept
    max_escalations: int = Field(default=1)
    # Retrieval confidence below this nudges the router up one capability tier.
    router_low_confidence_threshold: float = Field(default=0.35)
    # A grounding miss within this margin of the threshold is treated as
    # "borderline" — escalation is held if evidence is otherwise strong.
    escalation_grounding_margin: float = Field(default=0.15)
    # Minimum retrieval confidence for the escalation guard to trust the cheaper
    # model on a borderline grounding miss (and to escalate a refusal).
    escalation_min_confidence: float = Field(default=0.45)

    # ---- Adaptive pipeline (fast path for simple, well-supported queries) ----
    # When a query is low-complexity, retrieval confidence is high, and the
    # selected context is already compact, context compression is skipped — it
    # would trim little and risks dropping evidence the grounding check needs.
    fast_path_confidence: float = Field(default=0.45)
    fast_path_max_chunks: int = Field(default=4)

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def is_production(self) -> bool:
        return self.ninenine_env.lower() == "production"

    @property
    def is_test(self) -> bool:
        return self.ninenine_env.lower() == "test"

    @property
    def cors_origin_list(self) -> list[str]:
        """CORS origins as a clean list."""
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @field_validator("log_level")
    @classmethod
    def _normalize_log_level(cls, v: str) -> str:
        return v.upper()


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide singleton Settings instance."""
    return Settings()


settings = get_settings()
