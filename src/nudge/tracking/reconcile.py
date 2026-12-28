"""Turns the current findings of a deterministic check into items, and back.

A tracker owns the items whose key starts with its scope. Each run it states what it sees now; this
module makes the item list agree:

* a new finding becomes an open item;
* an item the tracker had closed as likely done reopens when its finding comes back;
* an open item whose finding is gone closes: ``done`` when the source shows the user closed it (a
  ticked checkbox), ``likely_done`` otherwise;
* ``done``, ``snoozed`` and ``dismissed`` were set by the user and are never changed here.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from nudge.domain import ItemKind, ItemStatus
from nudge.sources.markdown import Checkbox, plain_line
from nudge.storage import Store

TITLE_LIMIT = 120


def checkbox_texts(box: Checkbox, fallback: str) -> tuple[str, str]:
    """Title and detail of an item made from a checkbox. The detail holds what the title cannot:
    the full line when the title is cut, and the lines under the box; else ``fallback``."""
    line = plain_line(box.text) or box.text
    title = line.removesuffix(":")
    parts = [box.body]
    if len(title) > TITLE_LIMIT:
        title = title[: TITLE_LIMIT - 1].rstrip() + "…"
        parts.insert(0, line)
    return title, "\n\n".join(part for part in parts if part) or fallback


@dataclass(frozen=True)
class Finding:
    key: str
    kind: ItemKind
    title: str
    detail: str
    refs: tuple[str, ...]


@dataclass
class TrackCounts:
    added: int = 0
    reopened: int = 0
    closed: int = 0

    def __iadd__(self, other: TrackCounts) -> TrackCounts:
        self.added += other.added
        self.reopened += other.reopened
        self.closed += other.closed
        return self


def reconcile(
    store: Store,
    scope: str,
    findings: Iterable[Finding],
    *,
    absent_reason: str,
    closed_by_user: Mapping[str, str] | None = None,
) -> TrackCounts:
    """Make the items under ``scope`` match ``findings``. ``closed_by_user`` maps the key of a
    finding the user closed in the source to the reason shown on the item."""
    counts = TrackCounts()
    current: dict[str, Finding] = {}
    for finding in findings:
        if not finding.key.startswith(scope):
            raise ValueError(f"Finding key '{finding.key}' is outside scope '{scope}'")
        current.setdefault(finding.key, finding)

    for finding in current.values():
        title = finding.title.strip()[:TITLE_LIMIT]
        existing = store.item_by_key(finding.key)
        if existing is None:
            store.add_item(finding.kind, title, finding.detail, finding.refs, key=finding.key)
            counts.added += 1
        elif existing.status is ItemStatus.LIKELY_DONE:
            store.update_item(
                existing.id,
                title=title,
                detail=finding.detail,
                add_evidence=finding.refs,
                status=ItemStatus.OPEN,
                resolution="",
                expected=ItemStatus.LIKELY_DONE,
            )
            counts.reopened += 1
        elif existing.status is ItemStatus.OPEN and (existing.title, existing.detail) != (
            title,
            finding.detail,
        ):
            store.update_item(existing.id, title=title, detail=finding.detail)

    user_closed = closed_by_user or {}
    for item in store.items_with_key_prefix(scope):
        if item.status is not ItemStatus.OPEN or item.key in current:
            continue
        by_user = item.key in user_closed
        store.update_item(
            item.id,
            status=ItemStatus.DONE if by_user else ItemStatus.LIKELY_DONE,
            resolution=user_closed[item.key] if by_user else absent_reason,
            expected=ItemStatus.OPEN,
        )
        counts.closed += 1
    return counts
