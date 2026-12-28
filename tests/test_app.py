from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, time, timedelta
from pathlib import Path
from unittest.mock import patch

from nudge.app import AgentBusyError, Nudge, local_today
from nudge.cli import main
from nudge.config import LLMSettings, load_settings
from nudge.core.llm import LLMNotConfiguredError, LLMResponse
from nudge.core.llm.scripted import ScriptedLLM, reply
from nudge.domain import ItemKind, ItemStatus
from tests.support import make_repo, settings, write_note


class NudgeAppTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.vault = self.root / "Work Vault"
        self.vault.mkdir()
        make_repo(self.root / "repos" / "dirty")
        (self.root / "repos" / "dirty" / "wip.txt").write_text("wip", encoding="utf-8")
        self.settings = settings(self.root, vault=self.vault, git_roots=(self.root / "repos",))

    def test_agent_without_a_model_explains_how_to_configure_one(self) -> None:
        app = Nudge(self.settings)
        self.addCleanup(app.close)

        with self.assertRaisesRegex(LLMNotConfiguredError, r"\[llm\] provider"):
            app.run_agent("loose_ends")

    def test_agent_runs_with_an_injected_model(self) -> None:
        app = Nudge(self.settings, llm_factory=lambda _: ScriptedLLM([reply("ok")]))
        self.addCleanup(app.close)

        result = app.run_agent("loose_ends")

        self.assertTrue(result.completed)
        self.assertEqual(len(app.runs()), 1)

    def test_agent_run_tracks_checkboxes_first(self) -> None:
        write_note(self.vault, "Daily/today.md", "- [ ] Sonar bulgularını çöz")
        app = Nudge(self.settings, llm_factory=lambda _: ScriptedLLM([reply("ok")]))
        self.addCleanup(app.close)

        app.run_agent("loose_ends")

        self.assertEqual([i.title for i in app.items() if i.tracked], ["Sonar bulgularını çöz"])

    def test_collect_names_a_source_that_is_read_whole(self) -> None:
        write_note(self.vault, "a.md", "x")
        config = self.root / "nudge.toml"
        config.write_text(
            f'data_dir = "{self.root / "data2"}"\n[obsidian]\nvault = "{self.vault}"\n',
            encoding="utf-8",
        )
        app = Nudge(load_settings(config))
        app.save_source(replace(app.sources()[0], first_run_days=0))
        app.close()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main(["--config", str(config), "collect"])

        self.assertIn("obsidian: 1 in total", output.getvalue())

    def test_unknown_agent_is_rejected(self) -> None:
        app = Nudge(self.settings)
        self.addCleanup(app.close)

        with self.assertRaises(KeyError):
            app.run_agent("nope")

    def test_repo_report_lists_repositories_needing_attention(self) -> None:
        app = Nudge(self.settings)
        self.addCleanup(app.close)

        report = app.repo_report()

        self.assertEqual([s.name for s in report.needing_attention], ["dirty"])

    def test_obsidian_refs_link_to_the_app(self) -> None:
        app = Nudge(self.settings)
        self.addCleanup(app.close)

        self.assertEqual(
            app.evidence_link("obsidian:Daily/a b.md"),
            "obsidian://open?vault=Work%20Vault&file=Daily/a%20b",
        )
        self.assertIsNone(app.evidence_link("claude:s1#u1"))

    def test_user_marks_an_item_done(self) -> None:
        app = Nudge(self.settings)
        self.addCleanup(app.close)
        item = app.store.add_item(ItemKind.TASK, "t", "d", ["r"])

        app.set_item_status(item.id, ItemStatus.DONE)

        self.assertEqual(app.items([ItemStatus.OPEN]), [])

    def test_a_snoozed_item_leaves_the_list_until_its_day(self) -> None:
        app = Nudge(self.settings)
        self.addCleanup(app.close)
        item = app.store.add_item(ItemKind.TASK, "t", "d", ["r"])
        tomorrow = local_today() + timedelta(days=1)

        app.snooze_item(item.id, tomorrow)

        self.assertEqual(app.items([ItemStatus.OPEN]), [])
        with patch("nudge.app.local_today", return_value=tomorrow):
            self.assertEqual([i.id for i in app.items([ItemStatus.OPEN])], [item.id])

    def test_undo_returns_an_item_the_user_never_moved_to_its_place(self) -> None:
        app = Nudge(self.settings)
        self.addCleanup(app.close)
        ids = [app.store.add_item(ItemKind.TASK, t, "d", ["r"]).id for t in "abc"]
        before = app.item(ids[1])
        assert before is not None
        app.set_item_status(ids[1], ItemStatus.DONE)

        app.restore_item(before)

        self.assertEqual([item.id for item in app.items()], ids[::-1])

    def test_an_item_is_not_snoozed_without_a_future_day(self) -> None:
        app = Nudge(self.settings)
        self.addCleanup(app.close)
        item = app.store.add_item(ItemKind.TASK, "t", "d", ["r"])

        with self.assertRaises(ValueError):
            app.snooze_item(item.id, local_today())
        with self.assertRaises(ValueError):
            app.set_item_status(item.id, ItemStatus.SNOOZED)

        self.assertEqual([i.id for i in app.items([ItemStatus.OPEN])], [item.id])

    def test_undo_brings_back_the_day_of_a_snoozed_item(self) -> None:
        app = Nudge(self.settings)
        self.addCleanup(app.close)
        item = app.store.add_item(ItemKind.TASK, "t", "d", ["r"])
        before = app.snooze_item(item.id, local_today() + timedelta(days=3))
        app.set_item_status(item.id, ItemStatus.DONE)

        restored = app.restore_item(before)

        self.assertEqual(
            (restored.status, restored.snoozed_until), (before.status, before.snoozed_until)
        )

    def test_the_users_order_is_kept_and_new_items_come_on_top(self) -> None:
        write_note(self.vault, "Daily/today.md", "- [ ] a\n- [ ] b\n- [ ] c")
        app = Nudge(self.settings)
        self.addCleanup(app.close)
        app.track()
        ids = {item.title: item.id for item in app.items()}

        app.arrange_items([ids["b"], ids["c"], ids["a"]])
        write_note(self.vault, "Daily/today.md", "- [ ] a\n- [ ] b\n  changed\n- [ ] c\n- [ ] new")
        app.track()
        again = Nudge(self.settings)
        self.addCleanup(again.close)

        self.assertEqual([item.title for item in again.items()], ["new", "b", "c", "a"])

    def test_a_closed_item_returns_to_the_top_and_undo_to_its_place(self) -> None:
        app = Nudge(self.settings)
        self.addCleanup(app.close)
        ids = [app.store.add_item(ItemKind.TASK, title, "d", ["r"]).id for title in "abc"]
        app.arrange_items(ids)
        before = app.items()[1]

        app.set_item_status(before.id, ItemStatus.DONE)
        app.restore_item(before)
        self.assertEqual([item.title for item in app.items()], ["a", "b", "c"])

        app.set_item_status(before.id, ItemStatus.DONE)
        app.set_item_status(before.id, ItemStatus.OPEN)
        self.assertEqual([item.title for item in app.items()], ["b", "a", "c"])

    def test_a_snoozed_item_returns_to_the_top(self) -> None:
        app = Nudge(self.settings)
        self.addCleanup(app.close)
        ids = [app.store.add_item(ItemKind.TASK, title, "d", ["r"]).id for title in "abc"]
        app.arrange_items(ids)
        tomorrow = local_today() + timedelta(days=1)

        app.snooze_item(ids[2], tomorrow)
        with patch("nudge.app.local_today", return_value=tomorrow):
            self.assertEqual([item.title for item in app.items()], ["c", "a", "b"])

    def test_llm_status_reports_provider_and_key(self) -> None:
        configured = settings(
            self.root / "other",
            llm=LLMSettings(
                provider="openai_compatible", model="m", api_key_env="NUDGE_ABSENT_KEY"
            ),
        )
        app = Nudge(configured)
        self.addCleanup(app.close)

        status = app.llm_status("loose_ends")

        self.assertEqual(
            (status.provider, status.model, status.has_api_key), ("openai_compatible", "m", False)
        )


class CliTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        (self.root / "config").mkdir()
        self.config = self.root / "config" / "nudge.toml"
        make_repo(self.root / "repos" / "one")
        self.write_config(f'[git]\nroots = ["{self.root / "repos"}"]\n')

    def write_config(self, body: str) -> None:
        # Without data_dir the CLI would open the developer's real database under the home folder.
        self.config.write_text(f'data_dir = "{self.root / "data"}"\n{body}', encoding="utf-8")

    def run_cli(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--config", str(self.config), *args])
        return code, out.getvalue(), err.getvalue()

    def test_repos_command_summarises_repositories(self) -> None:
        code, out, _ = self.run_cli("repos")

        self.assertEqual(code, 0)
        self.assertIn("0 of 1 repositories need attention.", out)

    def test_track_command_needs_no_model(self) -> None:
        vault = self.root / "vault"
        write_note(vault, "Daily/today.md", "- [ ] Emre'ye haber ver")
        self.write_config(f'[obsidian]\nvault = "{vault}"\n')

        code, out, _ = self.run_cli("track")

        self.assertEqual(code, 0)
        self.assertIn("vault: 1 not okundu", out)
        self.assertIn("1 added, 0 reopened, 0 closed.", out)

    def test_run_without_a_model_exits_with_a_hint(self) -> None:
        code, _, err = self.run_cli("run", "loose_ends")

        self.assertEqual(code, 2)
        self.assertIn("No LLM is configured", err)

    def test_cli_writes_only_to_the_configured_data_dir(self) -> None:
        self.run_cli("repos")

        self.assertTrue((self.root / "data" / "nudge.sqlite3").is_file())

    def test_invalid_configuration_exits_with_the_error(self) -> None:
        self.write_config("[git]\nrots = []\n")

        code, _, err = self.run_cli("repos")

        self.assertEqual(code, 2)
        self.assertIn("unknown key", err)


class TwoThingsAtOnceTest(unittest.TestCase):
    def test_two_scans_at_once_add_a_new_checkbox_once(self) -> None:
        root = Path(tempfile.mkdtemp())
        for number in range(20):
            write_note(root / "vault", f"{number}.md", "- [ ] iş")
        app = Nudge(settings(root, vault=root / "vault"))
        self.addCleanup(app.close)

        with ThreadPoolExecutor(4) as pool:
            reports = [task.result() for task in [pool.submit(app.track) for _ in range(4)]]

        self.assertEqual(sum(report.counts.added for report in reports), 20)
        self.assertEqual(len(app.items()), 20)


MORNING = datetime(2026, 12, 29, 8, 30).astimezone()
"""After eight o'clock, the time the tests choose for the morning run."""


class MorningRunTest(unittest.TestCase):
    def setUp(self) -> None:
        root = Path(tempfile.mkdtemp())
        self.vault = root / "vault"
        write_note(self.vault, "a.md", "Raporu göndereceğimi söyledim.")
        self.settings = settings(root, vault=self.vault)
        self.llm = ScriptedLLM([reply("ok"), reply("ok")])
        self.app = Nudge(self.settings, llm_factory=lambda _: self.llm)
        self.addCleanup(self.app.close)

    def turn_on(self) -> None:
        self.app.save_morning_run(enabled=True, at=time(8), now=MORNING - timedelta(days=1))

    def test_it_is_off_until_the_user_turns_it_on(self) -> None:
        self.assertFalse(self.app.morning_run().enabled)
        self.assertIsNone(self.app.run_if_morning(now=MORNING))
        self.assertEqual(self.app.runs(), [])

    def test_it_runs_once_a_day_after_the_chosen_time(self) -> None:
        self.turn_on()

        self.assertIsNone(self.app.run_if_morning(now=MORNING.replace(hour=7)))
        self.assertIsNotNone(self.app.run_if_morning(now=MORNING))
        self.assertIsNone(self.app.run_if_morning(now=MORNING + timedelta(hours=5)))
        self.assertIsNotNone(self.app.run_if_morning(now=MORNING + timedelta(days=1)))
        self.assertEqual([run.automatic for run in self.app.runs()], [True, True])

    def test_after_days_without_nudge_it_still_waits_for_the_time(self) -> None:
        self.turn_on()
        later = MORNING + timedelta(days=4)

        self.assertIsNone(self.app.run_if_morning(now=later.replace(hour=7)))
        self.assertIsNotNone(self.app.run_if_morning(now=later))

    def test_turning_it_on_after_the_time_waits_for_the_next_day(self) -> None:
        self.app.save_morning_run(enabled=True, at=time(8), now=MORNING)

        self.assertIsNone(self.app.run_if_morning(now=MORNING))
        self.assertIsNotNone(self.app.run_if_morning(now=MORNING + timedelta(days=1)))

    def test_turning_it_on_before_the_time_runs_the_same_day(self) -> None:
        self.app.save_morning_run(enabled=True, at=time(9), now=MORNING)

        self.assertIsNotNone(self.app.run_if_morning(now=MORNING.replace(hour=9)))

    def test_a_later_time_chosen_after_the_run_waits_for_the_next_day(self) -> None:
        self.turn_on()
        self.app.run_if_morning(now=MORNING)
        self.app.save_morning_run(enabled=True, at=time(11), now=MORNING)

        self.assertIsNone(self.app.run_if_morning(now=MORNING.replace(hour=11)))
        self.assertIsNotNone(self.app.run_if_morning(now=MORNING.replace(hour=11, day=30)))

    def test_it_can_be_turned_off_again(self) -> None:
        self.turn_on()
        self.app.save_morning_run(enabled=False, at=time(8), now=MORNING - timedelta(days=1))

        self.assertIsNone(self.app.run_if_morning(now=MORNING))

    def test_the_setting_survives_a_restart(self) -> None:
        self.turn_on()

        again = Nudge(self.settings)
        self.addCleanup(again.close)

        self.assertEqual(again.morning_run(), self.app.morning_run())
        self.assertTrue(again.morning_run().enabled)

    def test_no_model_call_when_no_document_changed(self) -> None:
        self.turn_on()
        self.app.run_agent("loose_ends")
        calls = len(self.llm.requests)

        result = self.app.run_if_morning(now=MORNING)

        assert result is not None
        self.assertEqual((result.steps, len(self.llm.requests)), (0, calls))

    def test_a_failed_run_is_not_repeated_the_same_day(self) -> None:
        self.turn_on()
        self.llm = ScriptedLLM([])

        failed = self.app.run_if_morning(now=MORNING)

        assert failed is not None
        self.assertFalse(failed.completed)
        self.assertIsNone(self.app.run_if_morning(now=MORNING + timedelta(minutes=1)))

    def test_without_a_model_it_waits_and_keeps_the_day(self) -> None:
        app = Nudge(self.settings)
        self.addCleanup(app.close)
        self.turn_on()

        self.assertFalse(app.model_ready("loose_ends"))
        self.assertIsNone(app.run_if_morning(now=MORNING))
        self.assertIsNotNone(self.app.run_if_morning(now=MORNING))

    def test_a_second_run_does_not_start_while_one_is_in_progress(self) -> None:
        self.turn_on()
        app = self.app
        outcomes: list[object] = []

        def meanwhile(_: object) -> LLMResponse:
            outcomes.append(app.run_if_morning(now=MORNING))
            with self.assertRaises(AgentBusyError):
                app.run_agent("loose_ends")
            return reply("ok")

        self.llm = ScriptedLLM([meanwhile])
        app.run_agent("loose_ends")

        self.assertEqual(outcomes, [None])
        self.assertIsNotNone(app.run_if_morning(now=MORNING))


if __name__ == "__main__":
    unittest.main()
