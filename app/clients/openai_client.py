"""OpenAI implementation of LLMClient (Chat Completions API)."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, cast

import openai
from openai import OpenAI

from app.clients.llm import ChatTurn, LLMClient, LLMResult, ToolCall
from app.exceptions import AIRateLimitedError, AIServiceTimeoutError, AIUpstreamError

logger = logging.getLogger(__name__)


@contextmanager
def _translated_errors() -> Iterator[None]:
    """Turn OpenAI SDK errors into our own AI* errors, so callers never see SDK details."""
    try:
        yield
    # Order matters: APITimeoutError subclasses APIConnectionError, and
    # RateLimitError subclasses APIStatusError.
    except openai.APITimeoutError as exc:
        logger.error("OpenAI request timed out: %s", exc)
        raise AIServiceTimeoutError() from exc
    except openai.RateLimitError as exc:
        logger.error("OpenAI rate limit/quota error: %s", exc)
        raise AIRateLimitedError() from exc
    except openai.APIConnectionError as exc:
        logger.error("Could not connect to OpenAI: %s", exc)
        raise AIUpstreamError() from exc
    except openai.APIStatusError as exc:
        # Includes 401 (bad key) and 404 (unknown model). Details are logged
        # server-side only; the client just gets a generic message.
        logger.error("OpenAI returned HTTP %s: %s", exc.status_code, exc.message)
        raise AIUpstreamError() from exc
    except openai.OpenAIError as exc:
        logger.error("Unexpected OpenAI SDK error: %s", exc)
        raise AIUpstreamError() from exc


class OpenAILLMClient(LLMClient):
    def __init__(
        self,
        api_key: str,
        model: str,
        timeout_seconds: float,
        max_retries: int,
        reasoning_effort: str | None = None,
    ) -> None:
        # The SDK handles connection pooling and retries (with backoff) for us.
        self._client = OpenAI(api_key=api_key, timeout=timeout_seconds, max_retries=max_retries)
        self._model = model
        # Sent only on tool-calling requests (chat). Some models refuse tools unless
        # reasoning is switched off ("none"). None = do not send the setting at all.
        self._reasoning_effort = reasoning_effort

    def complete(self, system_prompt: str, user_message: str) -> LLMResult:
        with _translated_errors():
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
            )

        text = response.choices[0].message.content if response.choices else None
        if not text or not text.strip():
            logger.error("OpenAI returned an empty completion (model=%s)", response.model)
            raise AIUpstreamError("The AI provider returned an empty response.")

        self._log_usage(response)
        return LLMResult(text=text.strip(), model=response.model)

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatTurn:
        """One round of a tool-using conversation: send the messages and the tool
        definitions, get back either a final answer or tool calls."""
        extra: dict[str, Any] = {}
        if self._reasoning_effort:
            extra["reasoning_effort"] = self._reasoning_effort

        with _translated_errors():
            response = self._client.chat.completions.create(
                model=self._model,
                messages=cast(Any, messages),
                tools=cast(Any, tools),
                **extra,
            )

        if not response.choices:
            logger.error("OpenAI returned no choices (model=%s)", response.model)
            raise AIUpstreamError("The AI provider returned an empty response.")

        message = response.choices[0].message
        calls: list[ToolCall] = []
        for raw in message.tool_calls or []:
            function = getattr(raw, "function", None)  # skip any non-function tool kinds
            if function is None:
                continue
            calls.append(ToolCall(id=raw.id, name=function.name, arguments=function.arguments))

        text = message.content.strip() if message.content and message.content.strip() else None
        if text is None and not calls:
            logger.error("OpenAI returned an empty completion (model=%s)", response.model)
            raise AIUpstreamError("The AI provider returned an empty response.")

        # The model's own reply, in the shape the API wants it sent back next round.
        reply: dict[str, Any] = {"role": "assistant", "content": text}
        if calls:
            reply["tool_calls"] = [
                {
                    "id": c.id,
                    "type": "function",
                    "function": {"name": c.name, "arguments": c.arguments},
                }
                for c in calls
            ]

        self._log_usage(response)
        return ChatTurn(text=text, tool_calls=tuple(calls), model=response.model, message=reply)

    @staticmethod
    def _log_usage(response: Any) -> None:
        if response.usage:
            logger.info(
                "OpenAI usage: model=%s prompt_tokens=%s completion_tokens=%s",
                response.model,
                response.usage.prompt_tokens,
                response.usage.completion_tokens,
            )
