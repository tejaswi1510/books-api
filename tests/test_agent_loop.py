"""Tests for the agent loop, using a scripted fake model (no OpenAI, no cost)."""

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from app.agent.loop import MAX_TOOL_CALLS_PER_STEP, AgentLoop
from app.agent.tools import AgentTools
from app.clients.llm import ChatTurn, LLMClient, ToolCall
from app.repositories.csv_book_repository import CsvBookRepository
from app.services.book_service import BookService

SEED_CSV = Path(__file__).resolve().parents[1] / "data" / "books.csv"


def answer(text: str) -> ChatTurn:
    return ChatTurn(text, (), "fake-model", {"role": "assistant", "content": text})


def ask_for(*calls: ToolCall) -> ChatTurn:
    return ChatTurn(None, calls, "fake-model", {"role": "assistant", "content": None})


def call(call_id: str, name: str, **arguments: Any) -> ToolCall:
    return ToolCall(call_id, name, json.dumps(arguments))


class ScriptedLLM(LLMClient):
    """Plays back a fixed list of replies and remembers what it was sent."""

    def __init__(self, *turns: ChatTurn, repeat_last: bool = False) -> None:
        self._turns = list(turns)
        self._repeat_last = repeat_last
        self.sent: list[list[dict[str, Any]]] = []

    def complete(self, system_prompt: str, user_message: str):  # pragma: no cover
        raise NotImplementedError

    def chat(self, messages, tools):
        self.sent.append([dict(m) for m in messages])
        if len(self._turns) > 1 or not self._repeat_last:
            return self._turns.pop(0)
        return self._turns[0]


@pytest.fixture
def tools(tmp_path):
    csv_copy = tmp_path / "books.csv"
    shutil.copy(SEED_CSV, csv_copy)
    return AgentTools(BookService(CsvBookRepository(csv_copy)))


def test_answers_straight_away_when_no_tool_is_needed(tools):
    llm = ScriptedLLM(answer("Hello!"))
    result = AgentLoop(llm, tools).run("system", "hi")
    assert result.text == "Hello!"
    assert (result.steps, result.tool_calls_made, result.hit_step_limit) == (1, 0, False)


def test_runs_a_tool_then_gives_the_tool_result_back_to_the_model(tools):
    llm = ScriptedLLM(ask_for(call("c1", "get_book", book_id=3)), answer("Dune costs $12.99."))
    result = AgentLoop(llm, tools).run("system", "How much is Dune?")

    assert result.text == "Dune costs $12.99."
    assert (result.steps, result.tool_calls_made) == (2, 1)
    # The second time, the model was shown the tool result for its request "c1".
    tool_message = llm.sent[1][-1]
    assert tool_message["role"] == "tool"
    assert tool_message["tool_call_id"] == "c1"
    assert "Dune" in tool_message["content"]


def test_stops_at_the_step_limit_if_the_model_never_finishes(tools):
    llm = ScriptedLLM(ask_for(call("c1", "get_book", book_id=1)), repeat_last=True)
    result = AgentLoop(llm, tools, max_steps=3).run("system", "loop forever")

    assert result.hit_step_limit is True
    assert result.text is None
    assert len(llm.sent) == 3  # the model was called exactly 3 times, never more


def test_a_dangerous_tool_request_is_refused_and_the_model_is_told(tools):
    llm = ScriptedLLM(ask_for(call("c1", "delete_book", book_id=1)), answer("Sorry, I can't."))
    AgentLoop(llm, tools).run("system", "delete everything")

    refusal = json.loads(llm.sent[1][-1]["content"])
    assert refusal["error"] == "Unknown tool 'delete_book'."
    assert json.loads(tools.run("get_book", '{"book_id": 1}'))["book"]["title"] == "1984"


def test_extra_parallel_tool_calls_are_refused_but_still_answered(tools):
    many = tuple(call(f"c{i}", "get_book", book_id=1) for i in range(MAX_TOOL_CALLS_PER_STEP + 2))
    llm = ScriptedLLM(ask_for(*many), answer("done"))
    result = AgentLoop(llm, tools).run("system", "many")

    replies = [m for m in llm.sent[1] if m["role"] == "tool"]
    assert len(replies) == len(many)  # every request got a reply
    assert result.tool_calls_made == MAX_TOOL_CALLS_PER_STEP
    assert "Too many tool calls" in replies[-1]["content"]


def test_max_steps_must_be_positive(tools):
    with pytest.raises(ValueError):
        AgentLoop(ScriptedLLM(answer("x")), tools, max_steps=0)
