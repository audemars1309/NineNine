"""OpenAI chat-completions provider (backend-only)."""

from __future__ import annotations

from collections.abc import Iterator

from openai import APIConnectionError, APIError, OpenAI, RateLimitError

from app.core.logging import get_logger
from app.services.llm.base import (
    ChatMessage,
    LLMError,
    LLMResult,
    LLMUsage,
    StreamDelta,
    StreamEvent,
    StreamUsage,
    estimate_tokens,
)

logger = get_logger("ninenine.llm")


class OpenAIChatProvider:
    """Chat provider for OpenAI and any OpenAI-compatible server.

    Passing `base_url` targets a local/compatible inference server (Ollama `/v1`,
    LM Studio, vLLM, ...) through the exact same code path — the router never
    knows the difference. `name` records which provider ran, for telemetry.
    """

    def __init__(
        self, *, api_key: str, base_url: str | None = None, name: str = "openai"
    ) -> None:
        if not api_key and base_url is None:
            raise LLMError("OpenAI API key is not configured.")
        self._client = OpenAI(api_key=api_key or "not-needed", base_url=base_url)
        self._name = name

    @property
    def name(self) -> str:
        return self._name

    def _payload(self, messages: list[ChatMessage]) -> list[dict]:
        return [{"role": m.role, "content": m.content} for m in messages]

    def generate(
        self,
        *,
        messages: list[ChatMessage],
        model: str,
        max_tokens: int,
        temperature: float,
    ) -> LLMResult:
        try:
            resp = self._client.chat.completions.create(
                model=model,
                messages=self._payload(messages),  # type: ignore[arg-type]
                max_tokens=max_tokens,
                temperature=temperature,
            )
        except (RateLimitError, APIConnectionError) as exc:
            logger.error("OpenAI chat transient error: %s", type(exc).__name__)
            raise LLMError("The language model is temporarily unavailable.") from exc
        except APIError as exc:
            logger.error("OpenAI chat API error: %s", type(exc).__name__)
            raise LLMError("The language model returned an error.") from exc

        choice = resp.choices[0]
        text = choice.message.content or ""
        usage = (
            LLMUsage(resp.usage.prompt_tokens, resp.usage.completion_tokens)
            if resp.usage
            else LLMUsage(0, estimate_tokens(text))
        )
        return LLMResult(text=text, usage=usage, model=model)

    def stream(
        self,
        *,
        messages: list[ChatMessage],
        model: str,
        max_tokens: int,
        temperature: float,
    ) -> Iterator[StreamEvent]:
        try:
            stream = self._client.chat.completions.create(  # type: ignore[call-overload]
                model=model,
                messages=self._payload(messages),
                max_tokens=max_tokens,
                temperature=temperature,
                stream=True,
                stream_options={"include_usage": True},
            )
        except (RateLimitError, APIConnectionError, APIError) as exc:
            logger.error("OpenAI chat stream error: %s", type(exc).__name__)
            raise LLMError("The language model is temporarily unavailable.") from exc

        prompt_tokens = 0
        completion_text_len = 0
        final_usage: LLMUsage | None = None
        try:
            for chunk in stream:
                if chunk.usage is not None:
                    final_usage = LLMUsage(
                        chunk.usage.prompt_tokens, chunk.usage.completion_tokens
                    )
                if chunk.choices:
                    delta = chunk.choices[0].delta
                    if delta and delta.content:
                        completion_text_len += len(delta.content)
                        yield StreamDelta(text=delta.content)
        except (RateLimitError, APIConnectionError, APIError) as exc:
            logger.error("OpenAI chat stream interrupted: %s", type(exc).__name__)
            raise LLMError("The language model stream was interrupted.") from exc

        if final_usage is None:
            final_usage = LLMUsage(prompt_tokens, max(1, round(completion_text_len / 4)))
        yield StreamUsage(usage=final_usage, model=model)
