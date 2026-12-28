from __future__ import annotations

import unittest

from nudge.core.llm import ToolCall
from nudge.core.tools import Effect, ToolError, ToolRegistry, tool


@tool(
    "greet",
    "Greets someone.",
    {
        "name": {"type": "string"},
        "times": {"type": "integer", "minimum": 1, "maximum": 3, "default": 1},
        "tone": {"type": "string", "enum": ["warm", "dry"], "default": "warm"},
    },
)
def greet(name: str, times: int, tone: str) -> str:
    if name == "nobody":
        raise ToolError("Nobody to greet.")
    if name == "bug":
        raise ValueError("boom")
    return " ".join([f"hello {name} ({tone})"] * times)


@tool("write", "Writes state.", effect=Effect.WRITE_STATE)
def write() -> str:
    return "written"


def call(tool_name: str, /, **arguments: object) -> ToolCall:
    return ToolCall(id="1", name=tool_name, arguments=dict(arguments))


class ToolRegistryTest(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = ToolRegistry([greet])

    def test_spec_marks_arguments_without_default_as_required(self) -> None:
        schema = self.registry.specs()[0].parameters

        self.assertEqual(schema["required"], ["name"])
        self.assertFalse(schema["additionalProperties"])

    def test_defaults_are_applied(self) -> None:
        outcome = self.registry.execute(call("greet", name="Ada"))

        self.assertEqual(outcome.content, "hello Ada (warm)")
        self.assertFalse(outcome.is_error)

    def test_invalid_arguments_are_reported_to_the_model(self) -> None:
        outcome = self.registry.execute(call("greet", times=9, tone="loud", extra=True))

        self.assertTrue(outcome.is_error)
        for problem in ("missing 'name'", "unexpected 'extra'", "at most 3", "one of"):
            self.assertIn(problem, outcome.content)

    def test_booleans_are_not_integers(self) -> None:
        outcome = self.registry.execute(call("greet", name="Ada", times=True))

        self.assertTrue(outcome.is_error)
        self.assertIn("'times' must be integer", outcome.content)

    def test_unknown_tool_lists_the_available_ones(self) -> None:
        outcome = self.registry.execute(call("fly"))

        self.assertTrue(outcome.is_error)
        self.assertIn("Available: greet", outcome.content)

    def test_tool_errors_and_bugs_become_error_results(self) -> None:
        expected = self.registry.execute(call("greet", name="nobody"))
        bug = self.registry.execute(call("greet", name="bug"))

        self.assertEqual((expected.content, expected.is_error), ("Nobody to greet.", True))
        self.assertTrue(bug.is_error)
        self.assertIn("ValueError: boom", bug.content)

    def test_long_output_is_truncated(self) -> None:
        registry = ToolRegistry([greet], max_output_chars=10)

        outcome = registry.execute(call("greet", name="Ada", times=3))

        self.assertTrue(outcome.content.startswith("hello Ada "))
        self.assertIn("characters omitted", outcome.content)

    def test_write_tools_need_explicit_permission(self) -> None:
        with self.assertRaisesRegex(ValueError, "not allowed"):
            ToolRegistry([write])

        allowed = ToolRegistry([write], allowed_effects=frozenset({Effect.WRITE_STATE}))
        self.assertEqual(allowed.execute(call("write")).content, "written")

    def test_duplicate_names_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            ToolRegistry([greet, greet])


if __name__ == "__main__":
    unittest.main()
