"""Builds the configured :class:`LLMClient`."""

from __future__ import annotations

from urllib.parse import urlparse

from nudge.config import LLMSettings
from nudge.core.llm.base import LLMClient, LLMNotConfiguredError

REQUEST_TIMEOUT_S = 120.0
MAX_RETRIES = 2
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
LOCAL_PLACEHOLDER_KEY = "not-needed"
"""Sent to local servers such as Ollama, which ignore the key but the SDK requires one."""


def create_llm(settings: LLMSettings, *, api_key: str | None) -> LLMClient:
    """Return a client for ``settings.provider``.

    Raises:
        LLMNotConfiguredError: the provider is ``none``, its package is not installed, or it
            needs an API key that is not set.
    """
    if settings.provider == "none":
        raise LLMNotConfiguredError(
            "No LLM is configured. Set [llm] provider and model in config/nudge.toml; "
            "collectors, git hygiene and the UI work without one."
        )
    if settings.provider == "openai_compatible":
        return _openai_compatible(settings, api_key)
    raise LLMNotConfiguredError(f"Unknown LLM provider: {settings.provider}")


def _openai_compatible(settings: LLMSettings, api_key: str | None) -> LLMClient:
    try:
        import openai

        from nudge.core.llm.openai_compatible import OpenAICompatibleLLM
    except ImportError as exc:
        raise LLMNotConfiguredError(
            "The openai_compatible provider needs the 'llm' extra: uv sync --extra llm"
        ) from exc

    if not api_key:
        if not is_local(settings.base_url):
            raise LLMNotConfiguredError(
                f"No API key: set {settings.api_key_env} in the environment or in .env."
            )
        api_key = LOCAL_PLACEHOLDER_KEY

    client = openai.OpenAI(
        api_key=api_key,
        base_url=settings.base_url or None,
        timeout=REQUEST_TIMEOUT_S,
        max_retries=MAX_RETRIES,
    )
    return OpenAICompatibleLLM(model=settings.model, client=client)


def is_local(base_url: str) -> bool:
    return urlparse(base_url).hostname in LOCAL_HOSTS
