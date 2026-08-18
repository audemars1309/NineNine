"""Unit tests for the offline fake LLM provider (extractive + citations)."""

from __future__ import annotations

from app.services.llm.base import ChatMessage, StreamDelta, StreamUsage
from app.services.llm.fake_provider import FakeChatProvider

_PROMPT = (
    "Context:\n"
    "[1] Electronics may be returned within 30 days of purchase for a full refund.\n"
    "[2] The office mascot is a friendly otter.\n\n"
    "Question: What is the refund period for electronics?"
)


def _messages() -> list[ChatMessage]:
    return [ChatMessage("system", "sys"), ChatMessage("user", _PROMPT)]


def test_fake_extracts_grounded_answer_with_citation() -> None:
    result = FakeChatProvider().generate(
        messages=_messages(), model="gpt-4o-mini", max_tokens=200, temperature=0.2
    )
    assert "30 days" in result.text
    assert "[1]" in result.text
    assert result.usage.completion_tokens > 0


def test_fake_refuses_when_context_irrelevant() -> None:
    messages = [
        ChatMessage("user", "Context:\n[1] The sky is blue.\n\nQuestion: capital of France?")
    ]
    result = FakeChatProvider().generate(
        messages=messages, model="gpt-4o-mini", max_tokens=200, temperature=0.2
    )
    assert "could not find" in result.text.lower()


def test_fake_streaming_yields_deltas_then_usage() -> None:
    events = list(
        FakeChatProvider().stream(
            messages=_messages(), model="gpt-4o-mini", max_tokens=200, temperature=0.2
        )
    )
    deltas = [e for e in events if isinstance(e, StreamDelta)]
    usages = [e for e in events if isinstance(e, StreamUsage)]
    assert deltas
    assert len(usages) == 1
    reconstructed = "".join(d.text for d in deltas)
    assert "30 days" in reconstructed
