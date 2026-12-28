"""Small Markdown readers shared by the sources: checkboxes, frontmatter and sections."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from textwrap import dedent

_CHECKBOX = re.compile(r"^[ \t]*[-*+][ \t]+\[(?P<mark>.)\][ \t]+(?P<text>\S.*?)[ \t]*$")
_FENCE = re.compile(r"^[ \t]*(```|~~~)")
_HEADING = re.compile(r"^(?P<level>#{1,6})[ \t]+(?P<title>.+?)[ \t#]*$")
_LEADING_MARKS = re.compile(r"^(?:(?:#{1,6}|[-*+])\s+)+")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_BLANK_RUN = re.compile(r"\n{3,}")
_TAB_SIZE = 4


@dataclass(frozen=True)
class Checkbox:
    """One ``- [ ]`` line. Any mark other than a space closes it: ``[x]``, ``[-]``, ``[/]``…"""

    text: str
    """The line as written, Markdown included. It identifies the box, so it is never tidied here."""
    checked: bool
    body: str = ""
    """The lines indented under the box, with their common indentation removed."""


def checkboxes(markdown: str) -> list[Checkbox]:
    """Every checkbox outside fenced code blocks, in order.

    A body runs until a line indented no deeper than its box, or until the next checkbox: a nested
    box is a task of its own.
    """
    found: list[Checkbox] = []
    body: list[str] | None = None
    box_indent = 0
    in_fence = False

    def close_body() -> None:
        if body:
            found[-1] = replace(found[-1], body=_tidy_block(body))

    for raw in markdown.splitlines():
        line = raw.expandtabs(_TAB_SIZE)
        indent = len(line) - len(line.lstrip())
        fence = _FENCE.match(line)
        match = None if in_fence or fence else _CHECKBOX.match(raw)
        if match:
            close_body()
            found.append(Checkbox(match.group("text"), checked=match.group("mark") != " "))
            body, box_indent = [], indent
        elif body is not None:
            if line.strip() and indent <= box_indent and not in_fence:
                close_body()
                body = None
            else:
                body.append(line)
        if fence:
            in_fence = not in_fence
    close_body()
    return found


def plain_line(text: str) -> str:
    """One line without the Markdown that only makes sense rendered: leading heading and list
    marks, bold and code marks. Runs of whitespace, non-breaking spaces included, become one."""
    text = _LEADING_MARKS.sub("", " ".join(text.split()))
    return _BOLD.sub(r"\1", text).replace("`", "").strip()


def _tidy_block(lines: list[str]) -> str:
    text = dedent("\n".join(line.rstrip() for line in lines)).strip("\n")
    return _BLANK_RUN.sub("\n\n", text)


def frontmatter(markdown: str) -> dict[str, str]:
    """``key: value`` pairs of a leading ``---`` block; nested YAML is not needed and not read."""
    lines = markdown.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    values: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return values
        key, separator, value = line.partition(":")
        if separator and key.strip() and not key.startswith((" ", "\t")):
            values[key.strip()] = value.strip()
    return {}


def section(markdown: str, title: str) -> str:
    """Body of the first heading named ``title``, up to the next heading of the same or a higher
    level. Empty when there is no such heading."""
    lines = markdown.splitlines()
    for start, line in enumerate(lines):
        heading = _HEADING.match(line)
        if heading and heading.group("title").strip() == title:
            level = len(heading.group("level"))
            body: list[str] = []
            for following in lines[start + 1 :]:
                other = _HEADING.match(following)
                if other and len(other.group("level")) <= level:
                    break
                body.append(following)
            return "\n".join(body).strip()
    return ""
