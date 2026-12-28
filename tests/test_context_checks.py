from __future__ import annotations

import unittest

from nudge.domain import ItemKind
from nudge.sources.markdown import Checkbox
from nudge.sources.project_context import DecisionFile, IndexRow, WorkFile
from nudge.tracking.context_checks import (
    check_decisions,
    check_work_files,
    followup_findings,
)


def decision(number: str, status: str = "active", **front: str) -> DecisionFile:
    return DecisionFile(
        f"decisions/{number}-x.md", number, {"id": number, "status": status, **front}
    )


def row(number: str, status: str = "active") -> IndexRow:
    return IndexRow(number, f"{number}-x.md", status)


def work(path: str = "work/active/a.md", **changes: object) -> WorkFile:
    values: dict[str, object] = {
        "path": path,
        "title": "İş",
        "status": "in-progress",
        "decisions": ("bir", "iki"),
        "has_report": True,
        "decision_record": "",
    }
    values.update(changes)
    return WorkFile(**values)  # type: ignore[arg-type]


class DecisionChecksTest(unittest.TestCase):
    def keys(self, files: list[DecisionFile], index: list[IndexRow] | None) -> list[str]:
        return [finding.key for finding in check_decisions(files, index)]

    def test_consistent_record_has_no_findings(self) -> None:
        files = [decision("0001", "superseded by 0002"), decision("0002")]
        index = [row("0001", "superseded by 0002"), row("0002")]

        self.assertEqual(self.keys(files, index), [])

    def test_decision_missing_from_the_index(self) -> None:
        findings = check_decisions([decision("0001"), decision("0002")], [row("0001")])

        self.assertEqual([f.key for f in findings], ["context-check:decision-unindexed:0002"])
        self.assertEqual(findings[0].kind, ItemKind.REPO_FIX)
        self.assertEqual(
            findings[0].refs, ("context:decisions/0002-x.md", "context:decisions/README.md")
        )

    def test_index_row_without_a_file(self) -> None:
        self.assertEqual(
            self.keys([decision("0001")], [row("0001"), row("0002")]),
            ["context-check:decision-missing-file:0002"],
        )

    def test_status_must_match_ignoring_case_and_backticks(self) -> None:
        self.assertEqual(self.keys([decision("0001", "Active")], [row("0001", "`active`")]), [])
        self.assertEqual(
            self.keys(
                [decision("0001", "superseded by 0002"), decision("0002")],
                [row("0001"), row("0002")],
            ),
            ["context-check:decision-status:0001"],
        )

    def test_superseded_by_an_absent_decision(self) -> None:
        files = [decision("0001", "superseded by 0009")]

        self.assertEqual(
            self.keys(files, [row("0001", "superseded by 0009")]),
            ["context-check:decision-superseded-target:0001"],
        )

    def test_id_must_match_the_file_number(self) -> None:
        self.assertEqual(
            self.keys([decision("0001", id="0007")], [row("0001")]),
            ["context-check:decision-id:0001"],
        )

    def test_duplicate_numbers(self) -> None:
        files = [decision("0001"), DecisionFile("decisions/0001-y.md", "0001", {"id": "0001"})]

        self.assertIn("context-check:decision-duplicate:0001", self.keys(files, [row("0001")]))

    def test_missing_index_is_reported_only_when_decisions_exist(self) -> None:
        self.assertEqual(self.keys([], None), [])
        self.assertEqual(
            self.keys([decision("0001")], None), ["context-check:decision-index-missing"]
        )


class WorkFileChecksTest(unittest.TestCase):
    def test_closing_work_with_unasked_decisions(self) -> None:
        findings = check_work_files([work()])

        self.assertEqual(
            [f.key for f in findings], ["context-check:work-decisions:work/active/a.md"]
        )
        self.assertEqual(findings[0].kind, ItemKind.DECISION_CANDIDATE)
        self.assertIn("2 karar", findings[0].title)

    def test_work_counts_as_closing_by_report_status_or_folder(self) -> None:
        not_closing = {"has_report": False, "status": "in-progress"}

        self.assertEqual(check_work_files([work(**not_closing)]), [])
        self.assertEqual(len(check_work_files([work(**{**not_closing, "status": "done"})])), 1)
        self.assertEqual(len(check_work_files([work("work/done/2026-12/a.md", **not_closing)])), 1)

    def test_answered_record_or_no_decisions_needs_nothing(self) -> None:
        self.assertEqual(check_work_files([work(decision_record="yok")]), [])
        self.assertEqual(check_work_files([work(decision_record="0005")]), [])
        self.assertEqual(check_work_files([work(decisions=())]), [])


class FollowupsTest(unittest.TestCase):
    def test_open_lines_are_findings_and_ticked_lines_are_closed(self) -> None:
        boxes = [Checkbox("Rate limit testi", False), Checkbox("Sonar bulgusu", True)]

        findings, ticked = followup_findings(boxes, "context:followups.md")

        self.assertEqual([f.key for f in findings], ["followup:Rate limit testi"])
        self.assertEqual(findings[0].kind, ItemKind.REPO_FIX)
        self.assertEqual(findings[0].refs, ("context:followups.md",))
        self.assertEqual(list(ticked), ["followup:Sonar bulgusu"])


if __name__ == "__main__":
    unittest.main()
