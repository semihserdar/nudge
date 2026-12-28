from __future__ import annotations

import os
import re
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from nudge.config import ConfigError, load_settings, parse_settings

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class ConfigTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.config_path = self.tmp / "config" / "nudge.toml"
        self.config_path.parent.mkdir()

    def parse(self, raw: dict[str, object]):  # type: ignore[no-untyped-def]
        return parse_settings(raw, config_path=self.config_path)

    def test_example_configuration_loads(self) -> None:
        settings = load_settings(PROJECT_ROOT / "config" / "nudge.example.toml")

        self.assertEqual(settings.llm.provider, "none")
        self.assertEqual((settings.obsidian, settings.git.roots), (None, ()))
        self.assertEqual(settings.data_dir, Path.home() / ".local" / "share" / "nudge")

    def test_example_sources_are_valid_once_uncommented(self) -> None:
        example = (PROJECT_ROOT / "config" / "nudge.example.toml").read_text(encoding="utf-8")
        example = example.partition("[llm]")[0]
        setting = re.compile(r"^# (\[\w+\]$|\w+ = )", re.M)

        settings = self.parse(tomllib.loads(setting.sub(r"\1", example)))

        self.assertIsNotNone(settings.obsidian)
        self.assertIsNotNone(settings.project_context)
        self.assertEqual(len(settings.git.roots), 1)

    def test_missing_file_explains_how_to_create_it(self) -> None:
        with self.assertRaisesRegex(ConfigError, "nudge.example.toml"):
            load_settings(self.tmp / "absent.toml")

    def test_project_context_is_optional_and_needs_a_path(self) -> None:
        self.assertIsNone(self.parse({}).project_context)
        context = self.parse({"project_context": {"path": "/work/project-context"}}).project_context

        assert context is not None
        self.assertEqual(
            (context.path, context.followups_file), (Path("/work/project-context"), "followups.md")
        )
        with self.assertRaisesRegex(ConfigError, "'path' is required"):
            self.parse({"project_context": {}})

    def test_followups_file_must_stay_inside_the_project_context(self) -> None:
        for outside in ("../elsewhere.md", "/tmp/followups.md"):
            with self.subTest(outside), self.assertRaisesRegex(ConfigError, "inside"):
                self.parse({"project_context": {"path": "/c", "followups_file": outside}})

    def test_data_dir_inside_the_project_context_is_rejected(self) -> None:
        with self.assertRaisesRegex(ConfigError, "project_context.path"):
            self.parse({"data_dir": "/c/data", "project_context": {"path": "/c"}})

    def test_include_folders_must_name_something_inside_the_vault(self) -> None:
        for bad in ("", ".", "../other", "/etc"):
            with self.subTest(bad), self.assertRaisesRegex(ConfigError, "include_folders"):
                self.parse({"obsidian": {"vault": "/v", "include_folders": ["Projects", bad]}})

    def test_agent_search_is_a_switch(self) -> None:
        self.assertTrue(self.parse({}).git.agent_search)
        self.assertFalse(self.parse({"git": {"agent_search": False}}).git.agent_search)
        with self.assertRaisesRegex(ConfigError, "git.agent_search: expected bool"):
            self.parse({"git": {"agent_search": "no"}})

    def test_unknown_key_is_rejected(self) -> None:
        with self.assertRaisesRegex(ConfigError, r"git: unknown key\(s\): rots"):
            self.parse({"git": {"rots": ["/x"]}})

    def test_first_run_days_defaults_to_one_and_must_be_positive(self) -> None:
        self.assertEqual(self.parse({}).first_run_days, 1)
        self.assertEqual(self.parse({"first_run_days": 7}).first_run_days, 7)
        for bad in (0, "7", True):
            with self.subTest(value=bad), self.assertRaisesRegex(ConfigError, "first_run_days"):
                self.parse({"first_run_days": bad})

    def test_wrong_type_is_rejected(self) -> None:
        with self.assertRaisesRegex(ConfigError, "llm.max_steps: expected int"):
            self.parse({"llm": {"max_steps": "ten"}})

    def test_model_is_required_with_a_provider(self) -> None:
        with self.assertRaisesRegex(ConfigError, "llm.model: required"):
            self.parse({"llm": {"provider": "openai_compatible"}})

    def test_unknown_provider_is_rejected(self) -> None:
        with self.assertRaisesRegex(ConfigError, "llm.provider: must be one of"):
            self.parse({"llm": {"provider": "magic", "model": "x"}})

    def test_agent_override_changes_only_that_agent(self) -> None:
        settings = self.parse(
            {
                "llm": {
                    "provider": "openai_compatible",
                    "model": "base-model",
                    "agents": {"loose_ends": {"model": "agent-model", "max_steps": 5}},
                }
            }
        )

        self.assertEqual(settings.llm_for("loose_ends").model, "agent-model")
        self.assertEqual(settings.llm_for("loose_ends").max_steps, 5)
        self.assertEqual(settings.llm_for("weekly_report").model, "base-model")

    def test_agent_override_is_validated(self) -> None:
        with self.assertRaisesRegex(ConfigError, "llm.agents.loose_ends: unknown key"):
            self.parse({"llm": {"agents": {"loose_ends": {"modle": "x"}}}})

    def test_paths_are_expanded_and_relative_data_dir_is_project_relative(self) -> None:
        settings = self.parse({"data_dir": "state", "git": {"roots": ["~/code"]}})

        self.assertEqual(settings.data_dir, self.tmp / "state")
        self.assertEqual(settings.git.roots, (Path.home() / "code",))

    def test_data_dir_inside_a_source_is_rejected(self) -> None:
        vault = self.tmp / "vault"
        cases = {
            "obsidian.vault": {"data_dir": str(vault / "nudge"), "obsidian": {"vault": str(vault)}},
            "git.roots": {"data_dir": str(vault / "x"), "git": {"roots": [str(self.tmp)]}},
        }
        for key, raw in cases.items():
            with self.subTest(key=key), self.assertRaisesRegex(ConfigError, f"inside {key}"):
                self.parse(raw)

    def test_a_file_with_the_unused_claude_section_still_loads(self) -> None:
        settings = self.parse({"claude": {"projects_dir": "~/x"}, "first_run_days": 3})

        self.assertEqual(settings.first_run_days, 3)

    def test_api_key_comes_from_environment_before_dotenv(self) -> None:
        settings = self.parse({"llm": {"api_key_env": "NUDGE_TEST_KEY"}})
        (self.tmp / ".env").write_text("NUDGE_TEST_KEY='from-file'\n", encoding="utf-8")

        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("NUDGE_TEST_KEY", None)
            self.assertEqual(settings.api_key_for(settings.llm), "from-file")
            os.environ["NUDGE_TEST_KEY"] = "from-env"
            self.assertEqual(settings.api_key_for(settings.llm), "from-env")


if __name__ == "__main__":
    unittest.main()
