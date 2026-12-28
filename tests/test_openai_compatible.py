from __future__ import annotations

import json
import unittest
from typing import Any

import httpx2
import openai

from nudge.config import LLMSettings
from nudge.core.llm import LLMError, LLMNotConfiguredError, Message, Role, ToolCall, ToolSpec
from nudge.core.llm.factory import create_llm, is_local
from nudge.core.llm.openai_compatible import INVALID_ARGUMENTS_KEY, OpenAICompatibleLLM

SPEC = ToolSpec(
    name="read_evidence",
    description="Read one piece of evidence.",
    parameters={
        "type": "object",
        "properties": {"ref": {"type": "string"}},
        "required": ["ref"],
        "additionalProperties": False,
    },
)


def completion(message: dict[str, Any], *, finish_reason: str = "stop") -> dict[str, Any]:
    return {
        "id": "gen-1",
        "object": "chat.completion",
        "created": 0,
        "model": "test/model",
        "choices": [{"index": 0, "message": message, "finish_reason": finish_reason}],
        "usage": {"prompt_tokens": 120, "completion_tokens": 30, "total_tokens": 150},
    }


class FakeEndpoint:
    """An OpenAI-compatible server in memory: records requests, answers with canned bodies."""

    def __init__(self, *bodies: dict[str, Any], status: int = 200) -> None:
        self._bodies = list(bodies)
        self._status = status
        self.requests: list[dict[str, Any]] = []

    def client(self) -> openai.OpenAI:
        return openai.OpenAI(
            api_key="test-key",
            base_url="https://llm.invalid/v1",
            max_retries=0,
            http_client=httpx2.Client(transport=httpx2.MockTransport(self._handle)),
        )

    def _handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(json.loads(request.content))
        body = self._bodies.pop(0) if self._bodies else {"error": {"message": "boom"}}
        return httpx2.Response(self._status, json=body)


def llm_for(endpoint: FakeEndpoint) -> OpenAICompatibleLLM:
    return OpenAICompatibleLLM(model="test/model", client=endpoint.client())


class RequestTest(unittest.TestCase):
    def test_sends_system_prompt_conversation_and_tools_in_openai_format(self) -> None:
        endpoint = FakeEndpoint(completion({"role": "assistant", "content": "ok"}))
        conversation = [
            Message(role=Role.USER, content="Find loose ends."),
            Message(
                role=Role.ASSISTANT,
                content="",
                tool_calls=(ToolCall(id="c1", name="read_evidence", arguments={"ref": "ö"}),),
            ),
            Message(role=Role.TOOL, content="note text", tool_call_id="c1"),
        ]

        llm_for(endpoint).complete(system="You are nudge.", messages=conversation, tools=[SPEC])

        sent = endpoint.requests[0]
        self.assertEqual(sent["model"], "test/model")
        self.assertEqual(
            sent["messages"],
            [
                {"role": "system", "content": "You are nudge."},
                {"role": "user", "content": "Find loose ends."},
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "c1",
                            "type": "function",
                            "function": {"name": "read_evidence", "arguments": '{"ref": "ö"}'},
                        }
                    ],
                },
                {"role": "tool", "tool_call_id": "c1", "content": "note text"},
            ],
        )
        self.assertEqual(
            sent["tools"],
            [
                {
                    "type": "function",
                    "function": {
                        "name": "read_evidence",
                        "description": "Read one piece of evidence.",
                        "parameters": SPEC.parameters,
                    },
                }
            ],
        )

    def test_omits_tools_when_there_are_none(self) -> None:
        endpoint = FakeEndpoint(completion({"role": "assistant", "content": "ok"}))

        llm_for(endpoint).complete(system="s", messages=[Message(Role.USER, "hi")], tools=[])

        self.assertNotIn("tools", endpoint.requests[0])


class ResponseTest(unittest.TestCase):
    def test_reads_text_and_usage(self) -> None:
        endpoint = FakeEndpoint(completion({"role": "assistant", "content": "Done."}))

        response = llm_for(endpoint).complete(
            system="s", messages=[Message(Role.USER, "hi")], tools=[]
        )

        self.assertEqual(response.message.role, Role.ASSISTANT)
        self.assertEqual(response.message.content, "Done.")
        self.assertEqual(response.message.tool_calls, ())
        self.assertEqual((response.usage.input_tokens, response.usage.output_tokens), (120, 30))
        self.assertEqual(response.stop_reason, "stop")

    def test_reads_tool_calls(self) -> None:
        endpoint = FakeEndpoint(
            completion(
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "c1",
                            "type": "function",
                            "function": {"name": "read_evidence", "arguments": '{"ref": "a"}'},
                        },
                        {
                            "id": "c2",
                            "type": "function",
                            "function": {"name": "list_items", "arguments": ""},
                        },
                    ],
                },
                finish_reason="tool_calls",
            )
        )

        response = llm_for(endpoint).complete(
            system="s", messages=[Message(Role.USER, "hi")], tools=[SPEC]
        )

        self.assertEqual(response.message.content, "")
        self.assertEqual(
            response.message.tool_calls,
            (
                ToolCall(id="c1", name="read_evidence", arguments={"ref": "a"}),
                ToolCall(id="c2", name="list_items", arguments={}),
            ),
        )

    def test_malformed_arguments_reach_the_tool_registry_instead_of_failing_the_run(self) -> None:
        for raw in ('{"ref": ', '["a"]'):
            with self.subTest(raw=raw):
                endpoint = FakeEndpoint(
                    completion(
                        {
                            "role": "assistant",
                            "tool_calls": [
                                {
                                    "id": "c1",
                                    "type": "function",
                                    "function": {"name": "read_evidence", "arguments": raw},
                                }
                            ],
                        }
                    )
                )

                response = llm_for(endpoint).complete(
                    system="s", messages=[Message(Role.USER, "hi")], tools=[SPEC]
                )

                self.assertEqual(
                    response.message.tool_calls[0].arguments, {INVALID_ARGUMENTS_KEY: raw}
                )

    def test_reply_without_choices_is_an_llm_error(self) -> None:
        endpoint = FakeEndpoint({**completion({"role": "assistant"}), "choices": []})

        with self.assertRaisesRegex(LLMError, "no choices"):
            llm_for(endpoint).complete(system="s", messages=[Message(Role.USER, "hi")], tools=[])

    def test_http_errors_become_llm_errors(self) -> None:
        for status, name in ((401, "AuthenticationError"), (429, "RateLimitError")):
            with self.subTest(status=status):
                endpoint = FakeEndpoint(status=status)

                with self.assertRaisesRegex(LLMError, name):
                    llm_for(endpoint).complete(
                        system="s", messages=[Message(Role.USER, "hi")], tools=[]
                    )


class FactoryTest(unittest.TestCase):
    def settings(self, **overrides: Any) -> LLMSettings:
        values: dict[str, Any] = {
            "provider": "openai_compatible",
            "model": "anthropic/claude-haiku-5.5",
            "base_url": "https://openrouter.ai/api/v1",
        }
        return LLMSettings(**(values | overrides))

    def test_builds_a_client_for_the_configured_model(self) -> None:
        llm = create_llm(self.settings(), api_key="k")

        self.assertIsInstance(llm, OpenAICompatibleLLM)
        self.assertEqual(llm.model, "anthropic/claude-haiku-5.5")

    def test_a_remote_endpoint_without_a_key_is_not_configured(self) -> None:
        with self.assertRaisesRegex(LLMNotConfiguredError, "NUDGE_LLM_API_KEY"):
            create_llm(self.settings(), api_key=None)

    def test_a_local_endpoint_needs_no_key(self) -> None:
        llm = create_llm(self.settings(base_url="http://localhost:11434/v1"), api_key=None)

        self.assertIsInstance(llm, OpenAICompatibleLLM)

    def test_none_is_not_configured(self) -> None:
        with self.assertRaises(LLMNotConfiguredError):
            create_llm(LLMSettings(), api_key="k")

    def test_is_local(self) -> None:
        self.assertTrue(is_local("http://127.0.0.1:11434/v1"))
        self.assertTrue(is_local("http://localhost:11434/v1"))
        self.assertFalse(is_local("https://openrouter.ai/api/v1"))
        self.assertFalse(is_local(""))
