"""Tests for OpenAILLMClient with a stand-in for the OpenAI SDK (no network, no cost)."""

from types import SimpleNamespace
from typing import Any

import httpx
import openai
import pytest

from app.clients.openai_client import OpenAILLMClient
from app.exceptions import AIRateLimitedError, AIServiceTimeoutError, AIUpstreamError

REQUEST = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
TOOLS = [{"type": "function", "function": {"name": "search_books", "parameters": {}}}]


def reply(content: str | None = None, tool_calls: list[Any] | None = None) -> SimpleNamespace:
    message = SimpleNamespace(content=content, tool_calls=tool_calls)
    usage = SimpleNamespace(prompt_tokens=10, completion_tokens=5)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)], model="fake-1", usage=usage)


def tool_call(call_id: str, name: str, arguments: str) -> SimpleNamespace:
    return SimpleNamespace(
        id=call_id, type="function", function=SimpleNamespace(name=name, arguments=arguments)
    )


class StandIn:
    """Looks like OpenAI().chat.completions.create(...) and records what it was sent."""

    def __init__(self, result: Any = None, error: Exception | None = None) -> None:
        self.result, self.error, self.sent = result, error, {}
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs: Any) -> Any:
        self.sent = kwargs
        if self.error:
            raise self.error
        return self.result


def make_client(stand_in: StandIn) -> OpenAILLMClient:
    client = OpenAILLMClient("sk-test-not-real", "some-model", 5.0, 0)
    client._client = stand_in  # type: ignore[assignment]
    return client


def test_chat_returns_the_tool_calls_the_model_asked_for():
    stand_in = StandIn(reply(tool_calls=[tool_call("c1", "search_books", '{"genre": "Fantasy"}')]))
    turn = make_client(stand_in).chat([{"role": "user", "content": "hi"}], TOOLS)

    assert turn.text is None
    assert [(c.id, c.name, c.arguments) for c in turn.tool_calls] == [
        ("c1", "search_books", '{"genre": "Fantasy"}')
    ]
    # The model's reply is kept in the shape the API wants it sent back.
    assert turn.message["role"] == "assistant"
    assert turn.message["tool_calls"][0]["function"]["name"] == "search_books"


def test_chat_sends_the_messages_and_the_tool_definitions():
    stand_in = StandIn(reply(content="Hello"))
    messages = [{"role": "user", "content": "hi"}]
    make_client(stand_in).chat(messages, TOOLS)

    assert stand_in.sent["messages"] == messages
    assert stand_in.sent["tools"] == TOOLS
    assert stand_in.sent["model"] == "some-model"


def test_chat_returns_a_final_answer_when_no_tool_is_needed():
    turn = make_client(StandIn(reply(content="  The Hobbit costs $11.50.  "))).chat([], TOOLS)

    assert turn.text == "The Hobbit costs $11.50."
    assert turn.tool_calls == ()
    assert "tool_calls" not in turn.message
    assert turn.model == "fake-1"


def test_chat_refuses_an_empty_reply():
    with pytest.raises(AIUpstreamError):
        make_client(StandIn(reply(content="   "))).chat([], TOOLS)


def test_chat_with_no_choices_is_an_upstream_error():
    empty = SimpleNamespace(choices=[], model="fake-1", usage=None)
    with pytest.raises(AIUpstreamError):
        make_client(StandIn(empty)).chat([], TOOLS)


@pytest.mark.parametrize(
    ("sdk_error", "ours"),
    [
        (openai.APITimeoutError(request=REQUEST), AIServiceTimeoutError),
        (
            openai.RateLimitError(
                "slow down", response=httpx.Response(429, request=REQUEST), body=None
            ),
            AIRateLimitedError,
        ),
        (openai.APIConnectionError(request=REQUEST), AIUpstreamError),
        (
            openai.APIStatusError(
                "bad key", response=httpx.Response(401, request=REQUEST), body=None
            ),
            AIUpstreamError,
        ),
    ],
)
def test_sdk_errors_become_our_own_errors_for_chat_and_complete(sdk_error, ours):
    client = make_client(StandIn(error=sdk_error))
    with pytest.raises(ours):
        client.chat([], TOOLS)
    with pytest.raises(ours):
        client.complete("system", "question")


def test_complete_still_works_after_the_refactor():
    result = make_client(StandIn(reply(content="  hi  "))).complete("system", "question")
    assert (result.text, result.model) == ("hi", "fake-1")


def test_chat_sends_reasoning_effort_when_configured():
    stand_in = StandIn(reply(content="Hello"))
    client = make_client(stand_in)
    client._reasoning_effort = "none"
    client.chat([], TOOLS)
    assert stand_in.sent["reasoning_effort"] == "none"


def test_chat_leaves_reasoning_effort_out_when_not_configured():
    stand_in = StandIn(reply(content="Hello"))
    make_client(stand_in).chat([], TOOLS)
    assert "reasoning_effort" not in stand_in.sent


def test_complete_never_sends_reasoning_effort():
    stand_in = StandIn(reply(content="hi"))
    client = make_client(stand_in)
    client._reasoning_effort = "none"
    client.complete("system", "question")
    assert "reasoning_effort" not in stand_in.sent
