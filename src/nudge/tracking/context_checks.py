"""Consistency checks of a project memory repository, run without a model.

Each check reads records parsed by :mod:`nudge.sources.project_context` and states a problem as a
:class:`Finding`. The keys name the check and its subject, so a fixed problem closes its item and a
recurring one reopens it.
"""

from __future__ import annotations

import posixpath
import re
from collections import Counter

from nudge.domain import ItemKind
from nudge.sources.markdown import Checkbox
from nudge.sources.project_context import (
    DECISION_INDEX,
    DECISIONS_DIR,
    REF_PREFIX,
    DecisionFile,
    IndexRow,
    WorkFile,
)
from nudge.tracking.reconcile import Finding, checkbox_texts

CHECK_SCOPE = "context-check:"
FOLLOWUP_SCOPE = "followup:"

_SUPERSEDED_BY = re.compile(r"superseded by (?P<number>\d{4})", re.I)
_INDEX_REF = REF_PREFIX + DECISION_INDEX


def check_decisions(files: list[DecisionFile], index: list[IndexRow] | None) -> list[Finding]:
    """Decision files against the index: every decision is listed once, every row has its file,
    and the file and the row agree on status."""
    findings: list[Finding] = []
    by_number = {decision.number: decision for decision in files}

    for number, count in Counter(decision.number for decision in files).items():
        if count > 1:
            findings.append(
                _decision_finding(
                    f"duplicate:{number}",
                    f"Karar numarası {number} birden fazla dosyada kullanılmış",
                    f"`{DECISIONS_DIR}/` altında {count} dosya {number} numarasını taşıyor. Numara "
                    "bir kez verilir. Bitti: her numara tek bir karar dosyasında kalmış olmalı.",
                    [_ref(d.path) for d in files if d.number == number],
                )
            )

    for decision in files:
        declared = decision.front.get("id", "").strip()
        if declared and declared != decision.number:
            findings.append(
                _decision_finding(
                    f"id:{decision.number}",
                    f"Karar {decision.number} dosyasındaki id {declared}",
                    f"`{decision.path}` dosya adında {decision.number}, frontmatter'da `id: "
                    f"{declared}` yazıyor. Bitti: ikisi aynı numarayı göstermeli.",
                    [_ref(decision.path)],
                )
            )
        for target in _superseded_targets(decision.front.get("status", "")):
            if target not in by_number:
                findings.append(
                    _decision_finding(
                        f"superseded-target:{decision.number}",
                        f"Karar {decision.number}, olmayan {target} kararına işaret ediyor",
                        f"`{decision.path}` durumu `superseded by {target}`, ama {target} "
                        f"numaralı karar dosyası yok. Bitti: yerine geçen karar yazılmış ya da "
                        "durum düzeltilmiş olmalı.",
                        [_ref(decision.path)],
                    )
                )

    if index is None:
        if files:
            findings.append(
                _decision_finding(
                    "index-missing",
                    "Karar index'i yok",
                    f"`{DECISIONS_DIR}/` altında {len(files)} karar var ama `{DECISION_INDEX}` "
                    "yok. Bitti: index karar başına tek satırla yazılmış olmalı.",
                    [_ref(d.path) for d in files],
                )
            )
        return findings

    rows = {row.number: row for row in index}
    for decision in files:
        row = rows.get(decision.number)
        if row is None:
            findings.append(
                _decision_finding(
                    f"unindexed:{decision.number}",
                    f"Karar {decision.number} index'te yok",
                    f"`{decision.path}` var ama `{DECISION_INDEX}` index'inde satırı yok. Bitti: "
                    "index'e karar başına tek satır eklenmiş olmalı.",
                    [_ref(decision.path), _INDEX_REF],
                )
            )
            continue
        file_status = decision.front.get("status", "")
        if row.status and file_status and _normal(row.status) != _normal(file_status):
            findings.append(
                _decision_finding(
                    f"status:{decision.number}",
                    f"Karar {decision.number} durumu index'te farklı",
                    f"`{decision.path}` durumu `{file_status}`, index'te `{row.status}`. Geçersiz "
                    "kalan kararın durumu dosyada ve index'te birlikte değişir. Bitti: ikisi aynı "
                    "durumu göstermeli.",
                    [_ref(decision.path), _INDEX_REF],
                )
            )

    paths = {decision.path for decision in files}
    for row in index:
        target = posixpath.normpath(posixpath.join(DECISIONS_DIR, row.target))
        if target not in paths:
            findings.append(
                _decision_finding(
                    f"missing-file:{row.number}",
                    f"Index'teki karar {row.number} dosyası yok",
                    f"`{DECISION_INDEX}` index'i `{row.target}` dosyasına link veriyor ama dosya "
                    "yok. Karar silinmez; dosya taşındıysa link düzeltilir. Bitti: link var olan "
                    "bir karar dosyasını göstermeli.",
                    [_INDEX_REF],
                )
            )
    return findings


def check_work_files(files: list[WorkFile]) -> list[Finding]:
    """Work files whose decisions were never put to the user for the decision record.

    The question belongs to the end of the work, so a file counts once it is closing: its report
    is written, its status is ``done`` or it lies under ``work/done/``. A ``**Karar kaydı:**`` line
    with any value, "yok" included, means the question was answered.
    """
    findings: list[Finding] = []
    for work in files:
        closing = work.has_report or work.status == "done" or "/done/" in f"/{work.path}"
        if not work.decisions or not closing or work.decision_record:
            continue
        count = len(work.decisions)
        findings.append(
            Finding(
                key=f"{CHECK_SCOPE}work-decisions:{work.path}",
                kind=ItemKind.DECISION_CANDIDATE,
                title=f"{work.title}: {count} karar için kayıt sorusu bekliyor",
                detail=(
                    f'İş dosyasının "Kararlar" bölümünde {count} karar var, "Kalıcı bilgi" '
                    'bölümündeki "Karar kaydı" boş. Her biri için karar kaydına eklenip '
                    'eklenmeyeceği sorulmalı. Bitti: "Karar kaydı" satırında eklenen karar '
                    'numaraları ya da "yok" yazmalı.'
                ),
                refs=(_ref(work.path),),
            )
        )
    return findings


def followup_findings(boxes: list[Checkbox], ref: str) -> tuple[list[Finding], dict[str, str]]:
    """Open follow-ups as findings, and the keys of the ticked ones, which the user closed."""
    fallback = (
        f"Ertelenen eksiklik, `{ref.removeprefix(REF_PREFIX)}` listesinde. Bitti: satır "
        "işaretlenmiş ya da listeden çıkarılmış olmalı."
    )
    open_findings = []
    for box in boxes:
        if box.checked:
            continue
        title, detail = checkbox_texts(box, fallback)
        open_findings.append(
            Finding(FOLLOWUP_SCOPE + box.text, ItemKind.REPO_FIX, title, detail, (ref,))
        )
    ticked = {
        FOLLOWUP_SCOPE + box.text: "Takip listesinde işaretlendi." for box in boxes if box.checked
    }
    return open_findings, ticked


def _decision_finding(check: str, title: str, detail: str, refs: list[str]) -> Finding:
    return Finding(f"{CHECK_SCOPE}decision-{check}", ItemKind.REPO_FIX, title, detail, tuple(refs))


def _superseded_targets(status: str) -> list[str]:
    return [match.group("number") for match in _SUPERSEDED_BY.finditer(status)]


def _normal(status: str) -> str:
    return " ".join(status.strip("`").casefold().split())


def _ref(path: str) -> str:
    return REF_PREFIX + path
