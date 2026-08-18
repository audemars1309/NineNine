"""Deterministic offline LLM provider.

NOT a substitute for real model output in production. It is selected only when
LLM_PROVIDER=fake (tests / no-key local dev). It produces a genuinely grounded,
extractive answer built from the retrieved context passages in the prompt, with a
citation marker — enough to exercise the full pipeline (grounding, citations,
routing, streaming) offline. Telemetry records provider="fake" so it is never
mistaken for a real model response.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

from app.services.llm.base import (
    ChatMessage,
    LLMResult,
    LLMUsage,
    StreamDelta,
    StreamEvent,
    StreamUsage,
    estimate_tokens,
)

_PASSAGE_RE = re.compile(r"\[(\d+)\]\s*(.*?)(?=\n\[\d+\]|\Z)", re.DOTALL)
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
_WORD_RE = re.compile(r"[a-z0-9]+")

_NO_ANSWER = (
    "I could not find enough information in the provided documents to answer that."
)


def _tokens(text: str) -> set[str]:
    return set(_WORD_RE.findall(text.lower()))


def _stems(text: str) -> set[str]:
    # 5-char prefixes give light stemming so cover/covers/covering match.
    return {t[:5] for t in _WORD_RE.findall(text.lower()) if len(t) >= 4}


def _relevance(question_stems: set[str], text: str) -> int:
    return len(question_stems & _stems(text))


class FakeChatProvider:
    @property
    def name(self) -> str:
        return "fake"

    def _compose(self, messages: list[ChatMessage]) -> str:
        prompt = messages[-1].content if messages else ""
        context_part, _, question_part = prompt.partition("Question:")
        context = context_part.split("Context:", 1)[-1]
        question_stems = _stems(question_part)

        passages = _PASSAGE_RE.findall(context)
        if not passages or not question_stems:
            return _NO_ANSWER

        # Score each passage by (stem-aware) lexical overlap with the question.
        scored: list[tuple[int, int, str]] = []
        for num, text in passages:
            text = text.strip()
            scored.append((_relevance(question_stems, text), int(num), text))
        scored.sort(key=lambda t: t[0], reverse=True)

        if scored[0][0] == 0:
            return _NO_ANSWER

        # Build an answer from the best passage's most relevant sentence(s),
        # citing the source passages actually used.
        parts: list[str] = []
        cited: list[int] = []
        for overlap, num, text in scored[:2]:
            if overlap == 0:
                continue
            sentences = _SENTENCE_RE.split(text)
            best = max(sentences, key=lambda s: _relevance(question_stems, s))
            parts.append(best.strip())
            cited.append(num)

        answer = " ".join(parts).strip()
        citation = " ".join(f"[{n}]" for n in cited)
        return f"{answer} {citation}".strip()

    def generate(
        self,
        *,
        messages: list[ChatMessage],
        model: str,
        max_tokens: int,
        temperature: float,
    ) -> LLMResult:
        answer = self._compose(messages)
        prompt_len = sum(len(m.content) for m in messages)
        usage = LLMUsage(
            prompt_tokens=estimate_tokens_from_len(prompt_len),
            completion_tokens=estimate_tokens(answer),
        )
        return LLMResult(text=answer, usage=usage, model=model)

    def stream(
        self,
        *,
        messages: list[ChatMessage],
        model: str,
        max_tokens: int,
        temperature: float,
    ) -> Iterator[StreamEvent]:
        answer = self._compose(messages)
        # Yield word-by-word to exercise the streaming path.
        words = answer.split(" ")
        for i, word in enumerate(words):
            yield StreamDelta(text=word if i == 0 else " " + word)
        prompt_len = sum(len(m.content) for m in messages)
        yield StreamUsage(
            usage=LLMUsage(
                prompt_tokens=estimate_tokens_from_len(prompt_len),
                completion_tokens=estimate_tokens(answer),
            ),
            model=model,
        )


def estimate_tokens_from_len(char_len: int) -> int:
    return max(1, round(char_len / 4))
