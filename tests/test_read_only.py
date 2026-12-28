"""nudge reads its sources and never changes them (docs/decisions/0009).

Two complementary checks: a full run against real files must leave every byte and timestamp of
every source untouched, and no module outside storage may contain a file-writing call.
"""

from __future__ import annotations

import ast
import hashlib
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from nudge.agents.loose_ends import run_loose_ends
from nudge.app import Nudge
from nudge.core.llm.scripted import ScriptedLLM, call, reply
from nudge.domain import SourceEntry, SourceKind
from nudge.sources.git_repos import GitSource
from tests.support import git, make_repo, settings, write_note

SOURCE_ROOT = Path(__file__).resolve().parent.parent / "src" / "nudge"
NOW = datetime.now(UTC)
NOTE_REF = "obsidian:Daily/today.md"

# Calls that create, change or delete files. Only nudge.storage may use them, for its own database.
_WRITING_METHODS = {
    "write_text",
    "write_bytes",
    "unlink",
    "rmdir",
    "rename",
    "replace",
    "mkdir",
    "touch",
    "symlink_to",
    "hardlink_to",
    "chmod",
}
_WRITING_MODULES = {"shutil"}
_WRITING_OS_CALLS = {"remove", "unlink", "rename", "replace", "rmdir", "makedirs", "mkdir"}
_ALLOWED_PACKAGES = ("storage",)


def snapshot(root: Path) -> dict[str, tuple[str, int]]:
    """Content hash and modification time of every file under root, .git internals included."""
    state = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            state[path.relative_to(root).as_posix()] = (digest, path.stat().st_mtime_ns)
    return state


class SourcesStayUntouchedTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.sources = self.root / "sources"
        vault = self.sources / "vault"
        repos = self.sources / "repos"
        write_note(vault, "Daily/today.md", "- [ ] Commit the fix", NOW - timedelta(hours=1))
        busy = make_repo(repos / "busy", remote=self.sources / "remotes" / "busy.git")
        (busy / "README.md").write_text("stashed\n", encoding="utf-8")
        git(busy, "stash", "push", "-q", "-m", "wip")
        (busy / "draft.md").write_text("draft\n", encoding="utf-8")
        self.sha = git(busy, "rev-parse", "HEAD").strip()
        self.busy = busy
        self.plain = self.sources / "plain"
        write_note(self.plain, "calls.txt", "- [ ] Call the bank")
        context = self.sources / "context"
        write_note(context, "decisions/0001-first.md", "---\nid: 0001\nstatus: active\n---\n")
        write_note(context, "decisions/README.md", "| No | Karar | Durum |\n|---|---|---|\n")
        write_note(context, "followups.md", "- [ ] Rate limit testini yaz\n")
        self.settings = settings(
            self.root / "nudge",
            vault=vault,
            git_roots=(repos,),
            project_context=context,
        )

    def test_a_full_run_changes_no_file_in_any_source(self) -> None:
        before = snapshot(self.sources)
        llm = ScriptedLLM(
            [
                call("list_items", status="all"),
                call("list_evidence", source="obsidian"),
                call("list_evidence", source="context"),
                call("read_evidence", ref=NOTE_REF),
                call("read_evidence", ref="context:decisions/0001-first.md"),
                call("search_commits", repo="busy", text="initial"),
                call(
                    "record_item",
                    kind="task",
                    title="Fix'i commit'le",
                    detail="Notta açık.",
                    evidence_refs=[NOTE_REF],
                ),
                reply("done"),
            ]
        )

        app = Nudge(self.settings, llm_factory=lambda _: llm)
        self.addCleanup(app.close)
        app.note_tree(self.plain)
        app.save_source(SourceEntry(SourceKind.OBSIDIAN, "", self.plain))
        app.preview_evidence()
        app.repo_report()
        app.track()
        result = app.run_agent("loose_ends")
        GitSource(self.settings.git).show(self.busy, self.sha)
        run_loose_ends(self.settings, app.store, ScriptedLLM([reply("again")]))

        self.assertTrue(result.completed)
        tracked = sorted(item.title for item in app.items() if item.tracked)
        self.assertEqual(
            tracked,
            [
                "Call the bank",
                "Commit the fix",
                "Karar 0001 index'te yok",
                "Rate limit testini yaz",
            ],
        )
        self.assertEqual(len(app.items()), len(tracked) + 1)
        self.assertEqual(snapshot(self.sources), before)


class NoWritingCodeTest(unittest.TestCase):
    def test_only_storage_contains_file_writing_calls(self) -> None:
        offenders = []
        for path in sorted(SOURCE_ROOT.rglob("*.py")):
            relative = path.relative_to(SOURCE_ROOT)
            if relative.parts[0] in _ALLOWED_PACKAGES:
                continue
            offenders += [f"{relative}:{line} {what}" for line, what in _writing_calls(path)]

        self.assertEqual(offenders, [])


def _writing_calls(path: Path) -> list[tuple[int, str]]:
    return _writing_calls_in(path.read_text(encoding="utf-8"))


def _writing_calls_in(source: str) -> list[tuple[int, str]]:
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import | ast.ImportFrom):
            names = [alias.name for alias in node.names]
            module = getattr(node, "module", None) or ""
            if module in _WRITING_MODULES or any(name in _WRITING_MODULES for name in names):
                found.append((node.lineno, "imports shutil"))
        elif isinstance(node, ast.Call):
            what = _describe_writing_call(node)
            if what:
                found.append((node.lineno, what))
    return found


def _describe_writing_call(node: ast.Call) -> str:
    func = node.func
    if isinstance(func, ast.Name):
        return "open() for writing" if func.id == "open" and _opens_for_writing(node) else ""
    if not isinstance(func, ast.Attribute):
        return ""
    if isinstance(func.value, ast.Name) and func.value.id == "os":
        return f"os.{func.attr}()" if func.attr in _WRITING_OS_CALLS else ""
    if func.attr == "open":
        return ".open() for writing" if _opens_for_writing(node, mode_position=0) else ""
    if func.attr in _WRITING_METHODS and not _is_value_replace(node):
        return f".{func.attr}()"
    return ""


def _is_value_replace(node: ast.Call) -> bool:
    """``str.replace(a, b)`` and ``datetime.replace(tzinfo=...)`` build values;
    ``Path.replace(target)`` and ``Path.rename(target)`` move files."""
    assert isinstance(node.func, ast.Attribute)
    return node.func.attr == "replace" and (len(node.args) != 1 or bool(node.keywords))


def _opens_for_writing(node: ast.Call, mode_position: int = 1) -> bool:
    modes = list(node.args[mode_position : mode_position + 1])
    modes += [keyword.value for keyword in node.keywords if keyword.arg == "mode"]
    return any(
        isinstance(mode, ast.Constant)
        and isinstance(mode.value, str)
        and bool(set(mode.value) & set("wax+"))
        for mode in modes
    )


class ScannerTest(unittest.TestCase):
    """The scanner itself must catch writes, or the test above proves nothing."""

    def test_detects_file_writes(self) -> None:
        cases = [
            "path.write_text('x')",
            "path.unlink()",
            "path.replace(target)",
            "path.rename(target)",
            "path.mkdir()",
            "os.remove(p)",
            "open(p, 'w')",
            "open(p, mode='a')",
            "path.open('w')",
            "import shutil",
        ]
        for code in cases:
            with self.subTest(code=code):
                self.assertTrue(_writing_calls_in(code))

    def test_ignores_value_operations_and_reads(self) -> None:
        cases = [
            "text.replace('a', 'b')",
            "moment.replace(tzinfo=UTC)",
            "dataclasses.replace(obj, x=1)",
            "replace(obj, x=1)",
            "open(p)",
            "path.open(encoding='utf-8')",
            "path.read_text()",
        ]
        for code in cases:
            with self.subTest(code=code):
                self.assertEqual(_writing_calls_in(code), [])


if __name__ == "__main__":
    unittest.main()
