"""Tools an agent may call, and the registry that validates and runs them.

Two safety properties are enforced here rather than left to prompts:

* **Effects are declared.** Every tool says whether it only reads or writes nudge's own state.
  A registry is built with the effects it permits, and refuses a tool outside them. No tool in
  nudge writes outside its own database (docs/decisions/0004).
* **Failures go back to the model.** Bad arguments, unknown tools and handler errors become an
  error result the model can read and correct, instead of an exception that ends the run.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from nudge.core.llm.types import ToolCall, ToolSpec

DEFAULT_MAX_OUTPUT_CHARS = 12_000


class Effect(StrEnum):
    READ = "read"
    WRITE_STATE = "write_state"


class ToolError(Exception):
    """An expected failure whose message is shown to the model, e.g. 'note not found'."""


@dataclass(frozen=True)
class Tool:
    spec: ToolSpec
    handler: Callable[..., str]
    effect: Effect = Effect.READ

    @property
    def name(self) -> str:
        return self.spec.name


@dataclass(frozen=True)
class ToolOutcome:
    content: str
    is_error: bool = False


def tool(
    name: str,
    description: str,
    parameters: Mapping[str, Any] | None = None,
    *,
    effect: Effect = Effect.READ,
) -> Callable[[Callable[..., str]], Tool]:
    """Decorator turning a function into a :class:`Tool`.

    ``parameters`` maps argument names to JSON Schema property definitions. An argument is
    required unless its definition contains ``"default"``.
    """
    properties = dict(parameters or {})
    required = [key for key, schema in properties.items() if "default" not in schema]
    schema = {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }

    def decorate(handler: Callable[..., str]) -> Tool:
        return Tool(ToolSpec(name, description, schema), handler, effect)

    return decorate


class ToolRegistry:
    def __init__(
        self,
        tools: Iterable[Tool],
        *,
        allowed_effects: frozenset[Effect] = frozenset({Effect.READ}),
        max_output_chars: int = DEFAULT_MAX_OUTPUT_CHARS,
    ) -> None:
        self._tools: dict[str, Tool] = {}
        for item in tools:
            if item.effect not in allowed_effects:
                raise ValueError(f"Tool '{item.name}' has effect '{item.effect}', not allowed here")
            if item.name in self._tools:
                raise ValueError(f"Duplicate tool name: {item.name}")
            self._tools[item.name] = item
        self._max_output_chars = max_output_chars

    @property
    def names(self) -> list[str]:
        return list(self._tools)

    def specs(self) -> list[ToolSpec]:
        return [item.spec for item in self._tools.values()]

    def execute(self, call: ToolCall) -> ToolOutcome:
        item = self._tools.get(call.name)
        if item is None:
            available = ", ".join(self._tools)
            return ToolOutcome(f"Unknown tool '{call.name}'. Available: {available}", True)

        problems = validate_arguments(item.spec.parameters, call.arguments)
        if problems:
            problems += _leaked_arguments(item.spec.parameters, call.arguments)
            return ToolOutcome("Invalid arguments: " + "; ".join(problems), True)

        arguments = _with_defaults(item.spec.parameters, call.arguments)
        try:
            output = item.handler(**arguments)
        except ToolError as exc:
            return ToolOutcome(str(exc), True)
        except Exception as exc:  # a tool bug must not end the run; the model sees the error
            return ToolOutcome(f"Tool '{call.name}' failed: {type(exc).__name__}: {exc}", True)
        return ToolOutcome(self._truncate(output))

    def _truncate(self, output: str) -> str:
        if len(output) <= self._max_output_chars:
            return output
        omitted = len(output) - self._max_output_chars
        return output[: self._max_output_chars] + f"\n…[{omitted} characters omitted]"


_JSON_TYPES: dict[str, tuple[type, ...]] = {
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
    "boolean": (bool,),
    "array": (list,),
    "object": (dict,),
}


def validate_arguments(schema: Mapping[str, Any], arguments: Mapping[str, Any]) -> list[str]:
    """Check ``arguments`` against the subset of JSON Schema the tools use."""
    properties: Mapping[str, Any] = schema.get("properties", {})
    problems = [f"missing '{key}'" for key in schema.get("required", []) if key not in arguments]
    if schema.get("additionalProperties") is False:
        problems += [f"unexpected '{key}'" for key in arguments if key not in properties]
    for key, value in arguments.items():
        if key in properties:
            problems += _check_value(properties[key], value, key)
    return problems


def _leaked_arguments(schema: Mapping[str, Any], arguments: Mapping[str, Any]) -> list[str]:
    """Missing arguments the model wrote as markup inside another text argument.

    Some models do this after a long text. "missing 'x'" alone does not help them: from their side
    the argument was sent, so they repeat the same call.
    """
    missing = [key for key in schema.get("required", []) if key not in arguments]
    return [
        f"'{key}' was written inside the text of '{holder}': end '{holder}' where its text ends, "
        f"without any tag, and pass '{key}' as a separate argument"
        for key in missing
        for holder, value in arguments.items()
        if isinstance(value, str) and f'name="{key}"' in value
    ]


def _check_value(schema: Mapping[str, Any], value: Any, path: str) -> list[str]:
    expected = schema.get("type")
    if expected:
        kinds = _JSON_TYPES[expected]
        is_bool = isinstance(value, bool)
        if not isinstance(value, kinds) or (is_bool and expected in ("integer", "number")):
            return [f"'{path}' must be {expected}"]
    if "enum" in schema and value not in schema["enum"]:
        return [f"'{path}' must be one of {schema['enum']}"]
    problems: list[str] = []
    if expected == "integer" and "minimum" in schema and value < schema["minimum"]:
        problems.append(f"'{path}' must be at least {schema['minimum']}")
    if expected == "integer" and "maximum" in schema and value > schema["maximum"]:
        problems.append(f"'{path}' must be at most {schema['maximum']}")
    if expected == "array" and "items" in schema:
        for index, element in enumerate(value):
            problems += _check_value(schema["items"], element, f"{path}[{index}]")
    return problems


def _with_defaults(schema: Mapping[str, Any], arguments: Mapping[str, Any]) -> dict[str, Any]:
    merged = {
        key: definition["default"]
        for key, definition in schema.get("properties", {}).items()
        if "default" in definition
    }
    merged.update(arguments)
    return merged
