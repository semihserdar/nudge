"""The single interface every LLM provider implements."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from nudge.core.llm.types import LLMResponse, Message, ToolSpec


class LLMError(RuntimeError):
    """The provider failed to answer: network, authentication, rate limit or a malformed reply."""


class LLMNotConfiguredError(LLMError):
    """An agent that needs a model was started while ``llm.provider`` is ``none``."""


class LLMClient(Protocol):
    """One request to a model: system prompt, conversation and available tools in, one reply out.

    The agent loop, not the client, decides what happens next; a client never executes tools.
    """

    @property
    def model(self) -> str: ...

    def complete(
        self,
        *,
        system: str,
        messages: Sequence[Message],
        tools: Sequence[ToolSpec],
    ) -> LLMResponse: ...
