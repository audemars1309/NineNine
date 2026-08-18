"""LLM provider protocol, message/usage types, and shared helpers."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol, runtime_checkable


class LLMError(Exception):
    """Raised when an LLM provider fails. Carries a user-safe message."""


@dataclass
class ChatMessage:
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass
class LLMUsage:
    prompt_tokens: int
    completion_tokens: int

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


@dataclass
class LLMResult:
    text: str
    usage: LLMUsage
    model: str


# ---- Streaming event types ----
@dataclass
class StreamDelta:
    text: str


@dataclass
class StreamUsage:
    usage: LLMUsage
    model: str


StreamEvent = StreamDelta | StreamUsage


def estimate_tokens(text: str) -> int:
    """Rough token estimate (~4 chars/token) used when a provider reports no usage."""
    return max(1, round(len(text) / 4))


@runtime_checkable
class LLMProvider(Protocol):
    """Generates chat completions, with a streaming variant."""

    @property
    def name(self) -> str:
        """Provider identifier (e.g. "openai", "fake") — recorded in telemetry."""
        ...

    def generate(
        self,
        *,
        messages: list[ChatMessage],
        model: str,
        max_tokens: int,
        temperature: float,
    ) -> LLMResult:
        """Return a full completion with token usage."""
        ...

    def stream(
        self,
        *,
        messages: list[ChatMessage],
        model: str,
        max_tokens: int,
        temperature: float,
    ) -> Iterator[StreamEvent]:
        """Yield StreamDelta text pieces, then a final StreamUsage event."""
        ...
