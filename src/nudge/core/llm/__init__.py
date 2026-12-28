"""Provider-neutral LLM interface.

Agents depend only on :class:`LLMClient` and the message types; which provider and model answer
is a configuration choice (see ``config/nudge.example.toml`` and docs/decisions/0003).
"""

from nudge.core.llm.base import LLMClient, LLMError, LLMNotConfiguredError
from nudge.core.llm.factory import create_llm
from nudge.core.llm.types import LLMResponse, Message, Role, ToolCall, ToolSpec, Usage

__all__ = [
    "LLMClient",
    "LLMError",
    "LLMNotConfiguredError",
    "LLMResponse",
    "Message",
    "Role",
    "ToolCall",
    "ToolSpec",
    "Usage",
    "create_llm",
]
