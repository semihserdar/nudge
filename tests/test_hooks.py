"""The hooks of the coding agent, run as Claude Code does: JSON on stdin, exit code 2 blocks."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.support import git

ROOT = Path(__file__).resolve().parent.parent
HOOKS = ".claude/hooks"
# Joined here so that this file does not hold a text that looks like a key itself.
KEY = "ghp_" + "0123456789abcdefghijABCDEFGHIJ"
OWN_VALUE = "my-own-private-value"


class HookTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.repo = Path(directory.name) / "repo"
        shutil.copytree(ROOT / HOOKS, self.repo / HOOKS)
        for name in ("__init__.py", "redact.py"):
            self.write(f"src/nudge/{name}", (ROOT / "src/nudge" / name).read_text("utf-8"))
        self.write(".gitignore", ".env\n__pycache__/\n")
        self.write(
            ".env",
            f"# comment\nNUDGE_LLM_API_KEY='{OWN_VALUE}'\nEMPTY=\nNUDGE_CONFIG=config/nudge.toml\n",
        )
        git(self.repo, "init", "-q", "-b", "main")

    def write(self, name: str, text: str) -> None:
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self) -> None:
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "change")

    def run_hook(self, script: str, tool_input: dict[str, str]) -> tuple[int, str]:
        done = subprocess.run(
            [sys.executable, str(self.repo / HOOKS / script)],
            input=json.dumps({"tool_input": tool_input}),
            capture_output=True,
            text=True,
        )
        return done.returncode, done.stderr

    def command(self, command: str) -> tuple[int, str]:
        return self.run_hook("check_secrets.py", {"command": command})


class CheckSecretsTest(HookTest):
    def test_a_clean_repository_can_be_committed_and_pushed(self) -> None:
        self.assertEqual(self.command("git add -A && git commit -m first"), (0, ""))
        self.commit()
        self.assertEqual(self.command("git push -u origin main"), (0, ""))

    def test_a_key_stops_the_commit_and_is_not_repeated_in_the_message(self) -> None:
        self.write("notes/ayar ı.md", f"token {KEY}")

        for command in (
            "git commit -m x",
            "git add -A && git commit -m x",
            "git -C . --no-pager commit -m x",
            "git push",
        ):
            with self.subTest(command):
                code, message = self.command(command)
                self.assertEqual(code, 2)
                self.assertIn("notes/ayar ı.md", message)
                self.assertNotIn(KEY, message)

    def test_a_value_from_the_env_file_is_found_even_in_a_file_of_invented_secrets(self) -> None:
        path = "src/nudge/redact.py"
        self.write(path, (self.repo / path).read_text("utf-8") + f"# {OWN_VALUE}\n")

        code, message = self.command("git commit -m x")

        self.assertEqual(code, 2)
        self.assertIn(path, message)
        self.assertNotIn(OWN_VALUE, message)

    def test_a_private_file_added_by_force_stops_the_commit(self) -> None:
        git(self.repo, "add", "-f", ".env")

        code, message = self.command("git commit -m x")

        self.assertEqual(code, 2)
        self.assertIn(".env: a private file", message)

    def test_a_staged_key_is_found_after_it_was_removed_from_the_file(self) -> None:
        self.write("a.txt", KEY)
        git(self.repo, "add", "a.txt")
        self.write("a.txt", "clean")

        self.assertEqual(self.command("git commit -m x")[0], 2)

    def test_a_key_deleted_in_a_later_commit_still_stops_the_push(self) -> None:
        self.write("a.txt", KEY)
        self.commit()
        self.write("a.txt", "clean")
        self.commit()

        self.assertEqual(self.command("git commit --amend")[0], 0)
        code, message = self.command("git push")
        self.assertEqual(code, 2)
        self.assertIn("a.txt", message)

    def test_an_ordinary_setting_in_the_env_file_is_no_secret(self) -> None:
        self.write("README.md", "Ayar dosyası: config/nudge.toml")

        self.assertEqual(self.command("git commit -m x"), (0, ""))

    def test_commits_that_were_already_published_are_not_checked_again(self) -> None:
        remote = self.repo.parent / "remote.git"
        git(self.repo, "init", "-q", "--bare", str(remote))
        git(self.repo, "remote", "add", "origin", str(remote))
        self.write("a.txt", KEY)
        self.commit()
        git(self.repo, "push", "-q", "origin", "main")
        self.write("a.txt", "clean")
        self.commit()

        self.assertEqual(self.command("git push"), (0, ""))

    def test_other_commands_are_left_alone(self) -> None:
        self.write("a.txt", KEY)

        for command in ("git status", "git stash push", "git log --grep=commit", "ls", ""):
            with self.subTest(command):
                self.assertEqual(self.command(command), (0, ""))


class ProtectFilesTest(HookTest):
    def test_protected_files_cannot_be_edited(self) -> None:
        for name in (".env", "config/nudge.toml", "tests/test_read_only.py", "src/../.env"):
            with self.subTest(name):
                path = str(self.repo / name)
                code, message = self.run_hook("protect_files.py", {"file_path": path})
                self.assertEqual(code, 2)
                self.assertIn("protected", message)

    def test_other_files_can_be_edited(self) -> None:
        for name in (".env.example", "config/nudge.example.toml", "tests/test_app.py"):
            with self.subTest(name):
                path = str(self.repo / name)
                self.assertEqual(self.run_hook("protect_files.py", {"file_path": path}), (0, ""))


class ConfigurationTest(unittest.TestCase):
    def test_every_hook_is_registered_and_blocks_when_it_cannot_run(self) -> None:
        settings = json.loads((ROOT / ".claude/settings.json").read_text("utf-8"))
        handlers = [hook for group in settings["hooks"]["PreToolUse"] for hook in group["hooks"]]

        self.assertEqual({hook["onFailure"] for hook in handlers}, {"block"})
        self.assertEqual(
            {hook["args"][0].removeprefix("${CLAUDE_PROJECT_DIR}/") for hook in handlers},
            {str(path.relative_to(ROOT)) for path in (ROOT / HOOKS).glob("*.py")},
        )

    def test_this_repository_holds_no_secret(self) -> None:
        done = subprocess.run(
            [sys.executable, str(ROOT / HOOKS / "check_secrets.py")],
            input=json.dumps({"tool_input": {"command": "git commit"}}),
            capture_output=True,
            text=True,
        )
        self.assertEqual((done.returncode, done.stderr), (0, ""))


if __name__ == "__main__":
    unittest.main()
