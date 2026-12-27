"""The agent loop: the model asks for tools, our code runs them, repeat until answered.

Safety rules live here:
- a hard STEP LIMIT, so the model can never loop (or spend money) forever;
- a cap on tool calls per step;
- every tool request goes through AgentTools.run(), which refuses anything not allowed.
"""

import logging
from dataclasses import dataclass
from typing import Any

from app.agent.tools import TOOL_SPECS, AgentTools
from app.clients.llm import LLMClient

logger = logging.getLogger(__name__)

MAX_TOOL_CALLS_PER_STEP = 4


@dataclass(frozen=True)
class AgentResult:
    text: str | None  # the model's final answer; None if we stopped it at the step limit
    model: str
    steps: int  # how many times we called the model
    tool_calls_made: int
    hit_step_limit: bool


class AgentLoop:
    def __init__(self, llm: LLMClient, tools: AgentTools, max_steps: int = 5) -> None:
        if max_steps < 1:
            raise ValueError("max_steps must be at least 1")
        self._llm = llm
        self._tools = tools
        self._max_steps = max_steps

    def run(self, system_prompt: str, question: str) -> AgentResult:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": question},
        ]
        tool_calls_made = 0
        model = "unknown"

        for step in range(1, self._max_steps + 1):
            turn = self._llm.chat(messages, TOOL_SPECS)
            model = turn.model

            if not turn.tool_calls:
                logger.info("agent finished: steps=%d tool_calls=%d", step, tool_calls_made)
                return AgentResult(turn.text, model, step, tool_calls_made, hit_step_limit=False)

            # Keep the model's request in the conversation, then answer every request.
            messages.append(turn.message)
            for index, call in enumerate(turn.tool_calls):
                if index < MAX_TOOL_CALLS_PER_STEP:
                    output = self._tools.run(call.name, call.arguments)
                    tool_calls_made += 1
                else:
                    output = '{"error": "Too many tool calls in one step."}'
                messages.append({"role": "tool", "tool_call_id": call.id, "content": output})

        logger.warning("agent stopped at the step limit (%d)", self._max_steps)
        return AgentResult(None, model, self._max_steps, tool_calls_made, hit_step_limit=True)
