"""LLM provider abstraction.

The pipeline depends only on the LLMProvider protocol and `get_llm_provider`,
never on a concrete SDK. `openai` is the production backend; `fake` is a
deterministic, clearly-labelled offline provider for tests and no-key local dev.
"""

from app.services.llm.base import (
    ChatMessage,
    LLMError,
    LLMProvider,
    LLMResult,
    LLMUsage,
    StreamDelta,
    StreamUsage,
    estimate_tokens,
)
from app.services.llm.factory import get_llm_provider, resolve_llm_provider

__all__ = [
    "resolve_llm_provider",
    "ChatMessage",
    "LLMError",
    "LLMProvider",
    "LLMResult",
    "LLMUsage",
    "StreamDelta",
    "StreamUsage",
    "estimate_tokens",
    "get_llm_provider",
]
