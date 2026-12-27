"""Provider-agnostic LLM interface. Services depend on this, not on OpenAI directly,
so the provider (or a test fake) can be swapped without touching business logic."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class LLMResult:
    text: str
    model: str


@dataclass(frozen=True)
class ToolCall:
    """One request from the model: "please run this tool with these arguments"."""

    id: str
    name: str
    arguments: str  # raw JSON text, validated later by AgentTools


@dataclass(frozen=True)
class ChatTurn:
    """One reply from the model: either a final answer (text) or tool requests."""

    text: str | None
    tool_calls: tuple[ToolCall, ...]
    model: str
    message: dict[str, Any]  # the model's reply in message form, to send back next round


class LLMClient(ABC):
    @abstractmethod
    def complete(self, system_prompt: str, user_message: str) -> LLMResult:
        """Send one system + user message and return the model's text answer.

        Implementations must raise the AI* exceptions from app.exceptions on failure.
        """

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ChatTurn:
        """One round of a tool-using conversation. Not abstract on purpose, so older
        clients and test fakes keep working; clients that support agents override it."""
        raise NotImplementedError("This LLM client does not support tool calling.")
