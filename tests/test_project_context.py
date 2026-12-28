from __future__ import annotations

import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path

from nudge.config import ProjectContextSettings
from nudge.sources.markdown import Checkbox
from nudge.sources.project_context import (
    IndexRow,
    ProjectContextSource,
    parse_decision_index,
    parse_work_file,
)
from nudge.sources.text import MAX_NOTE_BYTES
from tests.support import write_note

INDEX = """# Kararlar

Text before the table.

| No | Karar | Durum | Tarih |
|---|---|---|---|
| [0001](0001-tek-sepet.md) | Tek sepet | active | 2026-12-14 |
| [0002](0002-csv-bicimi.md) | CSV biçimi | `superseded by 0003` | 2026-12-14 |
"""

# A work file in progress: template placeholders mean "not written yet".
WORK_FILE = """---
title: sipariş dışa aktarımını yenilemek
branch:
status: in-progress
---

# sipariş dışa aktarımını yenilemek

## Kararlar

- 2026-12-13, kullanıcı: Excel desteklenmeyecek. Reddedilen alternatifler:
  iki biçimi birden sunmak.
- 2026-12-13, kullanıcı: sütun adları onaylandı.

## Rapor

**2026-12-13.** Dışa aktarma tamamlandı.

## Kalıcı bilgi

- **Karar kaydı:**
- **Kural (`dev-standards`):**
"""

TEMPLATE = """---
title: <işin kısa adı>
status: draft
---

## Kararlar

<İş sırasında kullanıcının verdiği kararlar.
İş sonunda agent sorar.>

## Rapor

<İş bitince yazılır, tarihiyle:
- ne yapıldı>

## Kalıcı bilgi

- **Karar kaydı:** <eklenen karar numaraları veya "yok">
"""


class ParsersTest(unittest.TestCase):
    def test_index_rows_take_the_status_column(self) -> None:
        self.assertEqual(
            parse_decision_index(INDEX),
            [
                IndexRow("0001", "0001-tek-sepet.md", "active"),
                IndexRow("0002", "0002-csv-bicimi.md", "superseded by 0003"),
            ],
        )

    def test_work_file_decisions_report_and_record(self) -> None:
        work = parse_work_file("work/active/x.md", WORK_FILE)

        self.assertEqual(work.title, "sipariş dışa aktarımını yenilemek")
        self.assertEqual(work.status, "in-progress")
        self.assertEqual(len(work.decisions), 2)
        self.assertIn("iki biçimi birden sunmak", work.decisions[0])
        self.assertTrue(work.has_report)
        self.assertEqual(work.decision_record, "")

    def test_template_placeholders_count_as_not_written(self) -> None:
        work = parse_work_file("work/active/new.md", TEMPLATE)

        self.assertEqual(work.decisions, ())
        self.assertFalse(work.has_report)
        self.assertEqual(work.decision_record, "")

    def test_answered_decision_record_is_kept(self) -> None:
        work = parse_work_file(
            "w.md", WORK_FILE.replace("**Karar kaydı:**", "**Karar kaydı:** yok")
        )

        self.assertEqual(work.decision_record, "yok")


class ProjectContextSourceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp()) / "project-context"
        write_note(self.root, "decisions/README.md", INDEX)
        write_note(self.root, "decisions/_template.md", "---\nid: NNNN\n---\n")
        write_note(self.root, "decisions/0001-tek-sepet.md", "---\nid: 0001\nstatus: active\n---\n")
        write_note(self.root, "work/README.md", "# İş dosyaları")
        write_note(self.root, "work/_template.md", TEMPLATE)
        write_note(self.root, "work/active/x.md", WORK_FILE)
        write_note(self.root, "work/done/2026-12/y.md", WORK_FILE)

    def source(self, followups: str = "followups.md") -> ProjectContextSource:
        return ProjectContextSource(ProjectContextSettings(self.root, followups))

    def test_reads_records_and_skips_templates_and_indexes(self) -> None:
        source = self.source()

        self.assertTrue(source.available())
        self.assertEqual([d.number for d in source.decision_files()], ["0001"])
        self.assertEqual(len(source.decision_index() or []), 2)
        self.assertEqual(
            [w.path for w in source.work_files()], ["work/active/x.md", "work/done/2026-12/y.md"]
        )

    def test_followups_are_none_until_the_file_exists(self) -> None:
        source = self.source()
        self.assertIsNone(source.followups())

        write_note(self.root, "followups.md", "# Takip\n\n- [ ] Rate limit testi\n- [x] Bitti\n")

        self.assertEqual(
            source.followups(),
            [Checkbox("Rate limit testi", checked=False), Checkbox("Bitti", checked=True)],
        )
        self.assertEqual(source.followups_ref, "context:followups.md")

    def test_missing_repository_is_unavailable(self) -> None:
        source = ProjectContextSource(ProjectContextSettings(self.root / "absent"))

        self.assertFalse(source.available())
        self.assertEqual(source.decision_files(), [])
        self.assertIsNone(source.decision_index())
        self.assertEqual(source.work_files(), [])


class DocumentsTest(unittest.TestCase):
    def test_changed_records_are_returned_without_templates_and_indexes(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        old, new = datetime(2026, 12, 1, tzinfo=UTC), datetime(2026, 12, 20, tzinfo=UTC)
        write_note(root, "decisions/0001-a.md", "a", old)
        write_note(root, "decisions/README.md", "index", new)
        write_note(root, "work/_template.md", "template", new)
        write_note(root, "work/active/b.md", "password = hunter2secret", new)
        write_note(root, "features/c.md", "c", new)
        write_note(root, "followups.md", "- [ ] d", new)
        source = ProjectContextSource(ProjectContextSettings(path=root))

        everything = {item.ref for item in source.documents(None)}
        changed = {item.ref: item.text for item in source.documents(old)}

        recent = {"context:features/c.md", "context:work/active/b.md", "context:followups.md"}
        self.assertEqual(everything, {*recent, "context:decisions/0001-a.md"})
        self.assertEqual(set(changed), recent)
        self.assertNotIn("hunter2secret", changed["context:work/active/b.md"])

    def test_hidden_large_outside_and_broken_files_are_not_read(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "context"
        write_note(root, "work/a.md", "a")
        write_note(root, "work/.trash/b.md", "b")
        write_note(root, "work/c.md", "x" * (MAX_NOTE_BYTES + 1))
        outside = write_note(root.parent, "outside.md", "private")
        (root / "work" / "d.md").symlink_to(outside)
        (root / "work" / "e.md").symlink_to(root / "absent.md")
        source = ProjectContextSource(ProjectContextSettings(path=root))

        self.assertEqual([item.ref for item in source.documents(None)], ["context:work/a.md"])
        self.assertEqual([work.path for work in source.work_files()], ["work/a.md"])


if __name__ == "__main__":
    unittest.main()
