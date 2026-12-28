"""The parts of the interface that can be checked without a browser."""

from __future__ import annotations

import re
import unittest
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from nudge.core.loop import StopReason
from nudge.domain import Item, ItemKind, ItemStatus
from nudge.ui import layout
from nudge.ui.dashboard import LISTS, document_name, matches
from nudge.ui.layout import (
    KIND_LABELS,
    NAVIGATION,
    SHORTCUTS,
    STATUS_LABELS,
    STOP_LABELS,
    dark_preference,
    day_label,
    detail_after_title,
    short_model,
    theme_css,
    thousands,
)
from nudge.ui.snooze import snooze_choices

ROOT = Path(__file__).resolve().parent.parent


def tokens(selector: str) -> dict[str, str]:
    block = re.search(rf"^{re.escape(selector)} \{{(.*?)^\}}", theme_css(), re.S | re.M)
    assert block is not None
    return dict(re.findall(r"(--[\w-]+):\s*([^;]+);", block.group(1)))


def luminance(colour: str) -> float:
    channels = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def design_tokens() -> dict[str, str]:
    """The front matter of DESIGN.md as ``colors.light.bg`` → value."""
    front = (ROOT / "DESIGN.md").read_text("utf-8").split("---\n")[1]
    found: dict[str, str] = {}
    parents: list[str] = []
    for line in front.splitlines():
        match = re.match(r"( *)([\w-]+):(?: (.+))?$", line)
        if match is None:
            continue
        indent, name, value = match.groups()
        parents = [*parents[: len(indent) // 2], name]
        if value:
            found[".".join(parents)] = value.strip("\"'")
    return found


class DesignDocumentTest(unittest.TestCase):
    def test_it_names_the_colours_the_interface_uses(self) -> None:
        design = design_tokens()
        self.assertEqual(design["colors.primary"], tokens(":root")["--accent"])
        for group, selector in (("light", ":root"), ("dark", "body.body--dark")):
            with self.subTest(group):
                start = f"colors.{group}."
                written = {k.removeprefix(start): v for k, v in design.items() if start in k}
                used = {name[2:]: value for name, value in tokens(selector).items()}
                del used["shadow"]
                self.assertEqual(written, used)

    def test_text_sizes_and_corners_come_from_its_scale(self) -> None:
        design = design_tokens()
        text = {v for k, v in design.items() if k.endswith(".fontSize")}
        corners = {v for k, v in design.items() if k.startswith("rounded.")} | {"50%"}  # a dot
        rules = re.findall(r"([^{}]+)\{([^{}]*)\}", theme_css())
        for selector, body in rules:
            with self.subTest(selector.strip()):
                self.assertLessEqual(set(re.findall(r"border-radius: ([^;]+);", body)), corners)
                if "icon" not in selector and "n-grip" not in selector:
                    self.assertLessEqual(set(re.findall(r"font-size: ([^;]+);", body)), text)

    def test_the_pages_write_no_colour_or_style_of_their_own(self) -> None:
        for path in Path(layout.__file__).parent.glob("*.py"):
            with self.subTest(path.name):
                self.assertNotRegex(path.read_text("utf-8"), r"#[0-9a-fA-F]{6}\b|\brgb\(|\.style\(")


class FrameTest(unittest.TestCase):
    def test_the_logo_uses_colours_of_the_design(self) -> None:
        colours = set(re.findall(r'"(#[0-9a-f]{6})"', layout.logo_svg()))

        self.assertTrue(colours)
        self.assertLessEqual(colours, set(design_tokens().values()))

    def test_every_page_says_what_it_shows(self) -> None:
        for path, _, name, summary in NAVIGATION:
            with self.subTest(path):
                self.assertTrue(name and summary)


class ThemeTest(unittest.TestCase):
    def test_day_and_night_define_the_same_tokens(self) -> None:
        self.assertEqual(tokens(":root").keys(), tokens("body.body--dark").keys())

    def test_text_is_readable_in_both_modes(self) -> None:
        pairs = [
            (text, ground)
            for text in ("--text", "--text-soft", "--text-faint", "--accent")
            for ground in ("--bg", "--surface", "--surface-sunken", "--surface-hover")
        ]
        pairs += [(f"--{c}", f"--{c}-soft") for c in ("accent", "blue", "amber", "rose", "green")]
        pairs += [("--on-accent", "--accent"), ("--on-accent", "--accent-hover")]
        for selector in (":root", "body.body--dark"):
            palette = tokens(selector)
            for text, ground in pairs:
                with self.subTest(selector=selector, text=text, ground=ground):
                    low, high = sorted((luminance(palette[text]), luminance(palette[ground])))
                    self.assertGreaterEqual((high + 0.05) / (low + 0.05), 4.5)

    def test_every_used_token_is_defined(self) -> None:
        used = set(re.findall(r"var\((--[\w-]+)\)", theme_css()))
        self.assertLessEqual(used, tokens(":root").keys())

    def test_saved_choice_wins_and_otherwise_the_system_decides(self) -> None:
        self.assertIs(dark_preference("dark"), True)
        self.assertIs(dark_preference("light"), False)
        self.assertIsNone(dark_preference(None))
        self.assertIsNone(dark_preference("other"))


class LayerTest(unittest.TestCase):
    def test_the_interfaces_reach_the_rest_through_the_service(self) -> None:
        folder = Path(layout.__file__).parent
        for path in (*folder.glob("*.py"), folder.parent / "cli.py"):
            with self.subTest(path.name):
                self.assertNotRegex(
                    path.read_text("utf-8"),
                    r"(?m)^\s*(?:from|import) nudge\.(?:agents|sources|storage)\b",
                )


class ShortcutsTest(unittest.TestCase):
    def test_every_shortcut_in_the_pages_is_listed_in_the_help(self) -> None:
        listed = {key.lower() for key, _ in SHORTCUTS}
        used = set()
        for path in Path(layout.__file__).parent.glob("*.py"):
            used |= set(re.findall(r'data-shortcut="?([^\s"\'{}]+)', path.read_text("utf-8")))

        self.assertLessEqual({"b", "e", "y", "a", "z", "t", "k", "?"}, used)
        self.assertLessEqual({key.lower() for key in used}, listed)
        self.assertIn(f"1 - {len(NAVIGATION)}", listed)


class SnoozeTest(unittest.TestCase):
    def test_choices_are_future_days_and_each_day_is_offered_once(self) -> None:
        for offset in range(7):
            today = date(2026, 12, 28) + timedelta(days=offset)
            with self.subTest(today=today):
                days = [day for _, day in snooze_choices(today)]
                self.assertGreater(days[0], today)
                self.assertEqual(days, sorted(set(days)))
                self.assertIn(0, [day.weekday() for day in days])

    def test_a_day_is_written_in_turkish_with_the_year_when_it_differs(self) -> None:
        today = date(2026, 12, 28)
        self.assertEqual(day_label(date(2026, 12, 29), today), "29 Aralık Salı")
        self.assertEqual(day_label(date(2027, 1, 4), today), "4 Ocak 2027 Pazartesi")


class DashboardListsTest(unittest.TestCase):
    def test_every_status_is_shown_in_exactly_one_list(self) -> None:
        shown = [status for _, statuses, _ in LISTS.values() for status in statuses]
        self.assertCountEqual(shown, list(ItemStatus))


class SearchTest(unittest.TestCase):
    def setUp(self) -> None:
        now = datetime.now(UTC)
        self.item = Item(
            id="1",
            kind=ItemKind.TASK,
            title="ISBN aramasını İyileştir",
            detail="Index ekle",
            status=ItemStatus.OPEN,
            evidence_refs=("obsidian:Projeler/Katalog servisi.md",),
            first_seen=now,
            last_seen=now,
        )

    def test_every_word_must_occur_in_the_title_detail_or_document(self) -> None:
        for text in ("", "  ", "arama index", "katalog", "isbn", "ısbn", "iyileştir", "IYILEŞTIR"):
            with self.subTest(text=text):
                self.assertTrue(matches(self.item, text, None))
        self.assertFalse(matches(self.item, "arama yok", None))

    def test_the_kind_narrows_the_search(self) -> None:
        self.assertTrue(matches(self.item, "isbn", ItemKind.TASK))
        self.assertFalse(matches(self.item, "isbn", ItemKind.REPO_FIX))

    def test_items_of_the_agent_and_of_the_rules_can_be_shown_apart(self) -> None:
        by_agent, by_rule = self.item, replace(self.item, key="obsidian:not.md#1")

        self.assertTrue(matches(by_agent, "isbn", ItemKind.TASK, False))
        self.assertFalse(matches(by_agent, "isbn", ItemKind.TASK, True))
        self.assertTrue(matches(by_rule, "isbn", ItemKind.TASK, True))
        self.assertFalse(matches(by_rule, "isbn", ItemKind.TASK, False))
        self.assertTrue(matches(by_rule, "isbn", ItemKind.TASK))

    def test_a_document_is_named_without_folder_and_extension(self) -> None:
        names = {
            "obsidian:Projeler/Katalog servisi.md": "Katalog servisi",
            "obsidian@4:sunucu.txt": "sunucu",
            "context:decisions/0001-a.b.md": "0001-a.b",
        }
        for ref, name in names.items():
            self.assertEqual(document_name(ref), name)


class LabelsTest(unittest.TestCase):
    def test_every_value_has_a_label(self) -> None:
        self.assertEqual(KIND_LABELS.keys(), set(ItemKind))
        self.assertEqual(STATUS_LABELS.keys(), set(ItemStatus))
        self.assertEqual(STOP_LABELS.keys(), set(StopReason))

    def test_detail_continues_a_cut_title_and_is_otherwise_whole(self) -> None:
        self.assertEqual(detail_after_title("uzun sa…", "uzun satır\n\nek"), "…tır\n\nek")
        self.assertEqual(detail_after_title("kısa", "kısa ama ayrı"), "kısa ama ayrı")
        self.assertEqual(detail_after_title("agent…", "başka metin"), "başka metin")

    def test_short_model_and_numbers(self) -> None:
        self.assertEqual(short_model("anthropic/claude-haiku-5.5"), "claude-haiku-5.5")
        self.assertEqual(short_model("qwen3"), "qwen3")
        self.assertEqual(thousands(526432), "526.432")


if __name__ == "__main__":
    unittest.main()
