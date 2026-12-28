from __future__ import annotations

import os
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from nudge.config import GitSettings
from nudge.redact import MASK
from nudge.sources.git_repos import GitError, GitSource, ensure_read_only
from tests.support import git, make_repo


class GitSourceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.clean = make_repo(
            self.root / "team" / "clean", remote=self.root / "remotes" / "clean.git"
        )
        self.busy = make_repo(
            self.root / "team" / "busy", remote=self.root / "remotes" / "busy.git"
        )
        make_repo(self.root / "team" / "app" / "node_modules" / "dep")
        self.source = GitSource(GitSettings(roots=(self.root / "team",), max_depth=3))

    def test_discovers_repositories_and_skips_dependency_folders(self) -> None:
        names = [self.source.display_name(path) for path in self.source.repositories()]

        self.assertEqual(names, ["busy", "clean"])

    def test_clean_repository_needs_no_attention(self) -> None:
        status = self.source.status(self.clean)

        self.assertFalse(status.needs_attention)
        self.assertEqual(status.branch, "main")
        self.assertIsNotNone(status.last_commit)

    def test_reports_uncommitted_unpushed_and_stashed_work(self) -> None:
        (self.busy / "README.md").write_text("stashed change\n", encoding="utf-8")
        git(self.busy, "stash", "push", "-q", "-m", "half-done refactor")
        (self.busy / "local.txt").write_text("unpushed\n", encoding="utf-8")
        git(self.busy, "add", "local.txt")
        git(self.busy, "commit", "-q", "-m", "Add local note")
        (self.busy / "draft.md").write_text("draft\n", encoding="utf-8")

        status = self.source.status(self.busy)

        self.assertTrue(status.needs_attention)
        self.assertEqual(status.changed_files, ("draft.md",))
        self.assertEqual(len(status.unpushed), 1)
        self.assertTrue(status.unpushed[0].endswith("Add local note"))
        self.assertEqual(len(status.stashes), 1)
        self.assertIn("half-done refactor", status.stashes[0].subject)

    def test_turkish_file_names_are_readable(self) -> None:
        (self.busy / "özet_ığ.md").write_text("x", encoding="utf-8")

        self.assertEqual(self.source.status(self.busy).changed_files, ("özet_ığ.md",))

    @unittest.skipIf(os.geteuid() == 0, "root may enter every folder")
    def test_a_folder_that_may_not_be_entered_is_passed_over(self) -> None:
        for name, mode in (("closed", 0o000), ("list-only", 0o400)):
            folder = self.root / "team" / name
            (folder / "inner").mkdir(parents=True)
            folder.chmod(mode)
            self.addCleanup(folder.chmod, 0o700)

        self.assertEqual(len(self.source.repositories()), 2)

    def test_repository_without_a_remote_has_nothing_unpushed(self) -> None:
        local = make_repo(self.root / "team" / "local-only")

        status = self.source.status(local)

        self.assertFalse(status.has_remote)
        self.assertEqual(status.unpushed, ())
        self.assertFalse(status.needs_attention)

    def test_status_does_not_modify_the_repository(self) -> None:
        index = self.busy / ".git" / "index"
        before = index.stat().st_mtime_ns

        self.source.status(self.busy)

        self.assertEqual(index.stat().st_mtime_ns, before)

    def test_commits_include_every_author_since_a_date(self) -> None:
        commits = self.source.commits(self.busy, datetime.now(UTC) - timedelta(days=1))

        self.assertEqual([(c.author, c.subject) for c in commits], [("Ada Test", "Initial commit")])
        self.assertEqual(commits[0].repo, "busy")

    def test_secrets_in_commit_subjects_are_masked(self) -> None:
        git(self.busy, "commit", "-q", "--allow-empty", "-m", "set parola: Uydurma-48x")

        commits = self.source.commits(self.busy, datetime.now(UTC) - timedelta(days=1))

        self.assertIn(f"set parola: {MASK}", [commit.subject for commit in commits])

    def test_show_rejects_anything_but_a_hash(self) -> None:
        with self.assertRaises(GitError):
            self.source.show(self.busy, "--output=/tmp/x")

    def test_config_cannot_make_git_run_a_program(self) -> None:
        marker = self.root / "fsmonitor-ran"
        hook = self.root / "fsmonitor.sh"
        hook.write_text(f"#!/bin/sh\ntouch {marker}\n", encoding="utf-8")
        hook.chmod(0o755)
        git(self.busy, "config", "core.fsmonitor", str(hook))
        (self.busy / "draft.md").write_text("draft\n", encoding="utf-8")

        status = self.source.status(self.busy)

        self.assertEqual(status.changed_files, ("draft.md",))
        self.assertFalse(marker.exists())

    def test_empty_repository_is_not_an_error(self) -> None:
        empty = self.root / "team" / "empty"
        empty.mkdir()
        git(empty, "init", "-q", "-b", "main")

        status = self.source.status(empty)

        self.assertIsNone(status.last_commit)
        self.assertEqual(status.unpushed, ())


class ReadOnlyCommandTest(unittest.TestCase):
    def test_read_commands_are_allowed(self) -> None:
        for args in (
            ("status", "--porcelain"),
            ("log", "-1"),
            ("stash", "list"),
            ("remote",),
            ("rev-parse", "HEAD"),
            ("show", "abc1234"),
        ):
            with self.subTest(args=args):
                ensure_read_only(args)

    def test_commands_that_write_are_refused(self) -> None:
        for args in (
            ("commit", "-m", "x"),
            ("fetch",),
            ("stash",),
            ("stash", "pop"),
            ("remote", "add", "origin", "url"),
            ("checkout", "main"),
            ("log", "--output=/tmp/log"),
            ("gc",),
        ):
            with self.subTest(args=args), self.assertRaises(GitError):
                ensure_read_only(args)


if __name__ == "__main__":
    unittest.main()
