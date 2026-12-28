"""Client for any endpoint that speaks the OpenAI Chat Completions API.

OpenRouter, a local Ollama and OpenAI itself all accept this wire format, so one adapter covers
them; the endpoint is chosen by ``llm.base_url`` and the model by ``llm.model``. This module is
the only place that knows the wire format: it converts the provider-neutral messages of
:mod:`nudge.core.llm.types` to request dictionaries and the reply back.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

import openai

from nudge.core.llm.base import LLMError
from nudge.core.llm.types import LLMResponse, Message, Role, ToolCall, ToolSpec, Usage

INVALID_ARGUMENTS_KEY = "_invalid_arguments"
"""Argument key under which unparseable tool arguments are passed on.

The tool registry rejects the unknown key and the model reads that error, so it can retry the call
instead of the run failing on one malformed reply.
"""


class OpenAICompatibleLLM:
    def __init__(self, *, model: str, client: Any) -> None:
        """``client`` is an ``openai.OpenAI`` instance, or any object with the same
        ``chat.completions.create`` method (tests pass a fake)."""
        self._model = model
        self._client = client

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
        request: dict[str, Any] = {
            "model": self._model,
            "messages": to_wire_messages(system, messages),
        }
        if tools:
            request["tools"] = [to_wire_tool(spec) for spec in tools]
        try:
            response = self._client.chat.completions.create(**request)
        except openai.OpenAIError as exc:
            raise LLMError(f"{type(exc).__name__}: {exc}") from exc
        return from_wire_response(response)


def to_wire_messages(system: str, messages: Sequence[Message]) -> list[dict[str, Any]]:
    wire: list[dict[str, Any]] = [{"role": "system", "content": system}]
    for message in messages:
        if message.role is Role.TOOL:
            wire.append(
                {"role": "tool", "tool_call_id": message.tool_call_id, "content": message.content}
            )
        elif message.role is Role.ASSISTANT:
            entry: dict[str, Any] = {"role": "assistant", "content": message.content or None}
            if message.tool_calls:
                entry["tool_calls"] = [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.name,
                            "arguments": json.dumps(call.arguments, ensure_ascii=False),
                        },
                    }
                    for call in message.tool_calls
                ]
            wire.append(entry)
        else:
            wire.append({"role": "user", "content": message.content})
    return wire


def to_wire_tool(spec: ToolSpec) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": spec.name,
            "description": spec.description,
            "parameters": spec.parameters,
        },
    }


def from_wire_response(response: Any) -> LLMResponse:
    choices = getattr(response, "choices", None)
    if not choices:
        raise LLMError(f"The model returned no choices: {_describe_error(response)}")
    choice = choices[0]
    wire_message = choice.message
    calls = tuple(
        ToolCall(
            id=call.id,
            name=call.function.name,
            arguments=parse_arguments(call.function.arguments),
        )
        for call in (wire_message.tool_calls or ())
    )
    usage = getattr(response, "usage", None)
    return LLMResponse(
        message=Message(role=Role.ASSISTANT, content=wire_message.content or "", tool_calls=calls),
        usage=Usage(
            input_tokens=getattr(usage, "prompt_tokens", None) or 0,
            output_tokens=getattr(usage, "completion_tokens", None) or 0,
        ),
        stop_reason=choice.finish_reason or "",
    )


def parse_arguments(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {INVALID_ARGUMENTS_KEY: raw}
    if not isinstance(parsed, dict):
        return {INVALID_ARGUMENTS_KEY: raw}
    return parsed


def _describe_error(response: Any) -> str:
    error = getattr(response, "error", None)
    return str(error) if error else "empty response"
