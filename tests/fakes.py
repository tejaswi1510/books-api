"""Test doubles shared by several test modules."""

import json

from app.clients.llm import LLMClient, LLMResult


def llm_json(answer: str = "", book_ids=(), in_scope: bool = True) -> str:
    """Build the JSON string a well-behaved model would return."""
    return json.dumps({"in_scope": in_scope, "answer": answer, "book_ids": list(book_ids)})


class FakeLLM(LLMClient):
    """Stands in for OpenAI so tests are free, fast and offline."""

    def __init__(self, reply: str | None = None, error: Exception | None = None):
        self.reply = reply if reply is not None else llm_json("Dune costs $12.99.", [3])
        self.error = error
        self.calls: list[tuple[str, str]] = []

    def complete(self, system_prompt: str, user_message: str) -> LLMResult:
        self.calls.append((system_prompt, user_message))
        if self.error:
            raise self.error
        return LLMResult(text=self.reply, model="fake-model")


# ---- agent test doubles ------------------------------------------------------
def final_answer(text: str):
    """The model's last turn: plain text, no tool request."""
    from app.clients.llm import ChatTurn

    return ChatTurn(text, (), "fake-model", {"role": "assistant", "content": text})


def wants_tool(call_id: str, name: str, **arguments):
    """A model turn that asks our code to run one tool."""
    from app.clients.llm import ChatTurn, ToolCall

    call = ToolCall(call_id, name, json.dumps(arguments))
    return ChatTurn(None, (call,), "fake-model", {"role": "assistant", "content": None})


class ScriptedLLM(LLMClient):
    """Plays back a fixed list of model turns; repeats the last one if asked for more."""

    def __init__(self, *turns):
        self._turns = list(turns)
        self.sent: list[list[dict]] = []

    def complete(self, system_prompt: str, user_message: str):  # pragma: no cover
        raise NotImplementedError

    def chat(self, messages, tools):
        self.sent.append([dict(m) for m in messages])
        index = min(len(self.sent) - 1, len(self._turns) - 1)
        return self._turns[index]
