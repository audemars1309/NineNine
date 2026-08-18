"""LLM provider factory + per-model resolver.

`resolve_llm_provider` maps a normalized ModelConfig to a concrete provider, so
the orchestrator can generate with any enabled model (cloud or local) through one
interface. A global LLM_PROVIDER=fake forces the deterministic offline provider
for every model (tests / no-key dev).
"""

from __future__ import annotations

from app.core.config import settings
from app.services.llm.base import LLMError, LLMProvider
from app.services.llm.fake_provider import FakeChatProvider
from app.services.llm.openai_provider import OpenAIChatProvider
from app.services.models_registry import ModelConfig

_LOCAL_PROVIDERS = {"local", "openai_compatible", "ollama", "lmstudio", "vllm"}


def get_llm_provider() -> LLMProvider:
    """Legacy global provider (kept for compatibility)."""
    provider = settings.llm_provider.lower()
    if provider == "openai":
        return OpenAIChatProvider(api_key=settings.openai_api_key)
    if provider == "fake":
        return FakeChatProvider()
    raise LLMError(f"Unknown LLM provider: {settings.llm_provider!r}")


def resolve_llm_provider(model: ModelConfig) -> LLMProvider:
    """Return the concrete provider that should run the given model."""
    if settings.llm_provider.lower() == "fake":
        return FakeChatProvider()

    provider = model.provider.lower()
    if provider == "openai":
        return OpenAIChatProvider(api_key=settings.openai_api_key, name="openai")
    if model.is_local or provider in _LOCAL_PROVIDERS:
        base_url = model.endpoint or settings.local_llm_base_url
        return OpenAIChatProvider(
            api_key=settings.local_llm_api_key, base_url=base_url, name=model.provider
        )
    raise LLMError(f"No provider available for model {model.model_name!r}")
