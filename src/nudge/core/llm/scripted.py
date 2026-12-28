"""A deterministic stand-in for a model, used by the tests and by offline demos.

It replays a fixed list of replies, so an agent's loop, tools and storage can be exercised
end to end without a provider, a key or any cost.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from itertools import count
from typing import Any

from nudge.core.llm.base import LLMError
from nudge.core.llm.types import LLMResponse, Message, Role, ToolCall, ToolSpec, Usage

Step = LLMResponse | Callable[[Sequence[Message]], LLMResponse]

_call_ids = count(1)


class ScriptedLLM:
    def __init__(self, steps: Iterable[Step], *, model: str = "scripted") -> None:
        self._steps = list(steps)
        self._model = model
        self.requests: list[tuple[str, list[Message], list[ToolSpec]]] = []

    @property
    def model(self) -> str:
        return self._model

    def complete(
        self,
        *,
        system: str,
        messages: Sequence[Message],
        tools: Sequence[ToolSpec],
    ) -> LLMResponse:
        self.requests.append((system, list(messages), list(tools)))
        if not self._steps:
            raise LLMError("ScriptedLLM has no replies left")
        step = self._steps.pop(0)
        return step(messages) if callable(step) else step


def reply(text: str, *, input_tokens: int = 10, output_tokens: int = 5) -> LLMResponse:
    """A final answer: text and no tool call, which ends the agent loop."""
    return LLMResponse(
        message=Message(role=Role.ASSISTANT, content=text),
        usage=Usage(input_tokens, output_tokens),
        stop_reason="end_turn",
    )


def call(name: str, /, *, text: str = "", **arguments: Any) -> LLMResponse:
    """A reply that asks for one tool call."""
    tool_call = ToolCall(id=f"call_{next(_call_ids)}", name=name, arguments=arguments)
    return LLMResponse(
        message=Message(role=Role.ASSISTANT, content=text, tool_calls=(tool_call,)),
        usage=Usage(10, 5),
        stop_reason="tool_use",
    )
