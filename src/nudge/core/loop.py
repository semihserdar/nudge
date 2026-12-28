"""The agent loop: a model calls tools until it reaches its goal.

Each step sends the conversation to the model. If the reply asks for tools, the host runs them,
appends the results and asks again; if it asks for none, its text is the answer and the run ends.
The model decides which tool to call and when it is done. The host decides only the limits: a
maximum number of steps, a token budget and a run of failed steps, so a confused model cannot loop
forever or run up a bill.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from nudge.core.llm.base import LLMClient, LLMError
from nudge.core.llm.types import Message, Role, Usage
from nudge.core.tools import ToolRegistry
from nudge.core.trace import EventKind, TraceEvent, TraceSink


class StopReason(StrEnum):
    COMPLETED = "completed"
    MAX_STEPS = "max_steps"
    TOKEN_BUDGET = "token_budget"
    REPEATED_ERRORS = "repeated_errors"
    LLM_ERROR = "llm_error"
    INTERRUPTED = "interrupted"
    """Ended from outside the loop: the program was stopped or failed."""


@dataclass(frozen=True)
class Limits:
    max_steps: int = 25
    max_total_tokens: int = 200_000
    max_failed_steps: int = 3
    """Steps in a row in which every tool call failed. Each one resends the whole conversation, so
    a model that cannot correct its call is stopped long before the token budget is."""


@dataclass
class AgentResult:
    stop_reason: StopReason
    final_text: str
    steps: int
    usage: Usage
    messages: list[Message] = field(default_factory=list)
    error: str = ""

    @property
    def completed(self) -> bool:
        return self.stop_reason is StopReason.COMPLETED


class Agent:
    def __init__(
        self,
        *,
        name: str,
        system_prompt: str,
        llm: LLMClient,
        tools: ToolRegistry,
        limits: Limits | None = None,
        sink: TraceSink | None = None,
    ) -> None:
        self.name = name
        self.system_prompt = system_prompt
        self._llm = llm
        self._tools = tools
        self._limits = limits or Limits()
        self._sink = sink

    def run(self, task: str) -> AgentResult:
        messages = [Message(role=Role.USER, content=task)]
        usage = Usage()
        failed_steps = 0
        last_error = ""
        self._emit(EventKind.RUN_STARTED, 0, agent=self.name, model=self._llm.model, task=task)

        for step in range(1, self._limits.max_steps + 1):
            try:
                response = self._llm.complete(
                    system=self.system_prompt, messages=messages, tools=self._tools.specs()
                )
            except LLMError as exc:
                return self._finish(StopReason.LLM_ERROR, "", step, usage, messages, str(exc))

            usage += response.usage
            reply = response.message
            messages.append(reply)
            self._emit(
                EventKind.MODEL_REPLY,
                step,
                text=reply.content,
                tool_calls=[call.name for call in reply.tool_calls],
                input_tokens=response.usage.input_tokens,
                output_tokens=response.usage.output_tokens,
            )

            if not reply.tool_calls:
                return self._finish(StopReason.COMPLETED, reply.content, step, usage, messages)

            step_failed = True
            for call in reply.tool_calls:
                self._emit(EventKind.TOOL_CALL, step, tool=call.name, arguments=call.arguments)
                outcome = self._tools.execute(call)
                if outcome.is_error:
                    last_error = f"{call.name}: {outcome.content}"
                else:
                    step_failed = False
                self._emit(
                    EventKind.TOOL_RESULT,
                    step,
                    tool=call.name,
                    is_error=outcome.is_error,
                    content=outcome.content,
                )
                messages.append(
                    Message(
                        role=Role.TOOL,
                        content=outcome.content,
                        tool_call_id=call.id,
                        is_error=outcome.is_error,
                    )
                )

            failed_steps = failed_steps + 1 if step_failed else 0
            if failed_steps >= self._limits.max_failed_steps:
                return self._finish(
                    StopReason.REPEATED_ERRORS, "", step, usage, messages, last_error
                )
            if usage.total_tokens >= self._limits.max_total_tokens:
                return self._finish(StopReason.TOKEN_BUDGET, "", step, usage, messages)

        return self._finish(StopReason.MAX_STEPS, "", self._limits.max_steps, usage, messages)

    def _finish(
        self,
        reason: StopReason,
        text: str,
        steps: int,
        usage: Usage,
        messages: list[Message],
        error: str = "",
    ) -> AgentResult:
        self._emit(
            EventKind.RUN_FINISHED,
            steps,
            stop_reason=reason.value,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            error=error,
        )
        return AgentResult(reason, text, steps, usage, messages, error)

    def _emit(self, kind: EventKind, step: int, **data: object) -> None:
        if self._sink is not None:
            self._sink(TraceEvent(kind=kind, step=step, data=dict(data)))
