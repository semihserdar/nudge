from __future__ import annotations

import unittest

from nudge.core.llm import LLMResponse, Message, Role, Usage
from nudge.core.llm.scripted import ScriptedLLM, call, reply
from nudge.core.loop import Agent, Limits, StopReason
from nudge.core.tools import ToolRegistry, tool
from nudge.core.trace import EventKind, TraceRecorder


@tool("add", "Adds two integers.", {"a": {"type": "integer"}, "b": {"type": "integer"}})
def add(a: int, b: int) -> str:
    return str(a + b)


def make_agent(llm: ScriptedLLM, limits: Limits | None = None) -> tuple[Agent, TraceRecorder]:
    recorder = TraceRecorder()
    agent = Agent(
        name="calculator",
        system_prompt="You add numbers.",
        llm=llm,
        tools=ToolRegistry([add]),
        limits=limits,
        sink=recorder,
    )
    return agent, recorder


class AgentLoopTest(unittest.TestCase):
    def test_runs_tools_until_the_model_stops_calling_them(self) -> None:
        llm = ScriptedLLM([call("add", a=2, b=3), reply("The sum is 5.")])
        agent, recorder = make_agent(llm)

        result = agent.run("What is 2 + 3?")

        self.assertEqual(result.stop_reason, StopReason.COMPLETED)
        self.assertEqual(result.final_text, "The sum is 5.")
        self.assertEqual(result.steps, 2)
        self.assertEqual(result.usage, Usage(20, 10))
        tool_message = result.messages[2]
        self.assertEqual((tool_message.role, tool_message.content), (Role.TOOL, "5"))
        self.assertEqual(
            [event.kind for event in recorder.events],
            [
                EventKind.RUN_STARTED,
                EventKind.MODEL_REPLY,
                EventKind.TOOL_CALL,
                EventKind.TOOL_RESULT,
                EventKind.MODEL_REPLY,
                EventKind.RUN_FINISHED,
            ],
        )

    def test_model_sees_the_system_prompt_tools_and_tool_results(self) -> None:
        llm = ScriptedLLM([call("add", a=1, b=1), reply("2")])
        agent, _ = make_agent(llm)

        agent.run("1 + 1?")

        system, messages, tools = llm.requests[1]
        self.assertEqual(system, "You add numbers.")
        self.assertEqual([spec.name for spec in tools], ["add"])
        self.assertEqual(messages[-1].content, "2")

    def test_a_failing_tool_call_is_fed_back_and_the_run_continues(self) -> None:
        llm = ScriptedLLM([call("add", a=1), call("add", a=1, b=2), reply("3")])
        agent, recorder = make_agent(llm)

        result = agent.run("1 + 2?")

        self.assertTrue(result.completed)
        errors = [e for e in recorder.of_kind(EventKind.TOOL_RESULT) if e.data["is_error"]]
        self.assertEqual(len(errors), 1)
        self.assertIn("missing 'b'", errors[0].data["content"])

    def test_stops_at_the_step_limit(self) -> None:
        llm = ScriptedLLM([call("add", a=1, b=1) for _ in range(5)])
        agent, _ = make_agent(llm, Limits(max_steps=3))

        result = agent.run("loop")

        self.assertEqual(result.stop_reason, StopReason.MAX_STEPS)
        self.assertEqual(result.steps, 3)

    def test_stops_after_failing_steps_in_a_row(self) -> None:
        llm = ScriptedLLM([call("add", a=1) for _ in range(10)])
        agent, _ = make_agent(llm, Limits(max_failed_steps=3))

        result = agent.run("loop")

        self.assertEqual((result.stop_reason, result.steps), (StopReason.REPEATED_ERRORS, 3))
        self.assertIn("missing 'b'", result.error)

    def test_a_successful_call_resets_the_failure_count(self) -> None:
        bad, good = call("add", a=1), call("add", a=1, b=2)
        agent, _ = make_agent(
            ScriptedLLM([bad, bad, good, bad, bad, reply("3")]), Limits(max_failed_steps=3)
        )

        self.assertTrue(agent.run("1 + 2?").completed)

    def test_stops_when_the_token_budget_is_spent(self) -> None:
        expensive = LLMResponse(
            message=call("add", a=1, b=1).message, usage=Usage(900, 200), stop_reason="tool_use"
        )
        agent, _ = make_agent(
            ScriptedLLM([expensive, reply("never")]), Limits(max_total_tokens=1000)
        )

        result = agent.run("spend")

        self.assertEqual(result.stop_reason, StopReason.TOKEN_BUDGET)

    def test_provider_failure_ends_the_run_with_the_error(self) -> None:
        agent, recorder = make_agent(ScriptedLLM([]))

        result = agent.run("anything")

        self.assertEqual(result.stop_reason, StopReason.LLM_ERROR)
        self.assertIn("no replies left", result.error)
        self.assertEqual(recorder.events[-1].data["stop_reason"], "llm_error")

    def test_first_message_is_the_task(self) -> None:
        llm = ScriptedLLM([reply("done")])
        agent, _ = make_agent(llm)

        agent.run("the task")

        self.assertEqual(llm.requests[0][1], [Message(role=Role.USER, content="the task")])


if __name__ == "__main__":
    unittest.main()
