"""Tools of the loose-ends agent.

Read tools look at the evidence index; git is only searched, to verify that work is finished. The
two write tools change only nudge's own item list, and refuse an item that cites no evidence
collected in this run.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from nudge.agents.evidence import EvidenceIndex
from nudge.core.tools import Effect, Tool, ToolError, tool
from nudge.domain import Item, ItemKind, ItemStatus, SourceKind
from nudge.sources.git_repos import GitError, GitSource
from nudge.storage import Store

PAGE_SIZE = 30
PAGE_CHARS = 8_000
"""A page of ``list_evidence`` stops at this size, well below the registry's output limit, so a
page is never truncated and the model never re-requests what it could not see."""
READ_CHARS = 10_000
"""A page of ``read_evidence``, below the registry's output limit for the same reason."""
_LISTABLE_SOURCES = [SourceKind.OBSIDIAN.value, SourceKind.CONTEXT.value]
_RESOLUTIONS = [ItemStatus.LIKELY_DONE.value, ItemStatus.DISMISSED.value]
_LIST_FILTERS = [*(status.value for status in ItemStatus), "all"]
_TRACKED = (
    "Item {id} is tracked from its source line or check and closes on its own when that line is "
    "ticked or removed or the problem is fixed. Leave it as it is."
)
_DECIDED = {
    ItemStatus.DONE: "is finished",
    ItemStatus.DISMISSED: "is not real work",
    ItemStatus.SNOOZED: "is put off to a later day",
}
"""What an item says that the agent may not take back: these are the developer's decisions."""


class LooseEndsTools:
    def __init__(
        self,
        index: EvidenceIndex,
        store: Store,
        git: GitSource | None,
        in_scope: Callable[[str], bool] = lambda ref: True,
    ) -> None:
        """``in_scope`` tells whether a ref may be read under the current settings. Items that rest
        only on other refs are not shown: their titles quote documents the user has closed off."""
        self._index = index
        self._store = store
        self._git = git
        self._in_scope = in_scope
        self._repos: dict[str, Path] | None = None

    def all(self) -> list[Tool]:
        tools = [
            tool(
                "list_evidence",
                "List the changed documents of one source, oldest first, "
                "as 'ref | time | title | preview'. A page may hold fewer entries than the "
                "limit; its first line gives the offset of the next page.",
                {
                    "source": {"type": "string", "enum": _LISTABLE_SOURCES},
                    "offset": {"type": "integer", "minimum": 0, "default": 0},
                    "limit": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 50,
                        "default": PAGE_SIZE,
                    },
                },
            )(self.list_evidence),
            tool(
                "read_evidence",
                "Read one document by its ref. A long one comes in pages; the last line then gives "
                "the offset of the next page.",
                {
                    "ref": {"type": "string"},
                    "offset": {"type": "integer", "minimum": 0, "default": 0},
                },
            )(self.read_evidence),
            tool(
                "list_items",
                "List items as 'id | kind | status | title | evidence refs'. Items kept by nudge "
                "from checkboxes and checks appear as 'auto | title'; you cannot change them.",
                {"status": {"type": "string", "enum": _LIST_FILTERS, "default": "open"}},
            )(self.list_items),
            tool(
                "record_item",
                "Add an open item, or update one when item_id is given. "
                "Cite the evidence refs it is based on.",
                # The long free text comes last: models that lose track of the call format do so
                # after a long text, and then write the arguments that follow into it.
                {
                    "kind": {"type": "string", "enum": [kind.value for kind in ItemKind]},
                    "evidence_refs": {"type": "array", "items": {"type": "string"}},
                    "item_id": {"type": "string", "default": ""},
                    "title": {"type": "string"},
                    "detail": {"type": "string"},
                },
                effect=Effect.WRITE_STATE,
            )(self.record_item),
            tool(
                "resolve_item",
                "Mark a tracked item as likely done or as not real work, with the reason.",
                {
                    "item_id": {"type": "string"},
                    "status": {"type": "string", "enum": _RESOLUTIONS},
                    "reason": {"type": "string"},
                },
                effect=Effect.WRITE_STATE,
            )(self.resolve_item),
        ]
        if self._git is not None:
            tools.append(
                tool(
                    "search_commits",
                    "Search commit subjects of one repository (all authors) for a text, "
                    "case-insensitive. Use it to check whether work is already finished.",
                    {
                        "repo": {"type": "string"},
                        "text": {"type": "string"},
                        "days": {"type": "integer", "minimum": 1, "maximum": 90, "default": 14},
                    },
                )(self.search_commits)
            )
        return tools

    def repo_names(self) -> list[str]:
        """Repositories ``search_commits`` can look in."""
        return list(self._known_repos())

    def list_evidence(self, source: str, offset: int, limit: int) -> str:
        entries = self._index.of_source(SourceKind(source))
        rows: list[str] = []
        size = 0
        for item in entries[offset : offset + limit]:
            row = (
                f"{item.ref} | {item.timestamp:%Y-%m-%d %H:%M} | {item.title} | {item.preview(160)}"
            )
            if rows and size + len(row) > PAGE_CHARS:
                break
            rows.append(row)
            size += len(row) + 1
        if not rows:
            return f"No {source} evidence at offset {offset} (total {len(entries)})."
        end = offset + len(rows)
        more = f"; next offset {end}" if end < len(entries) else "; last page"
        return "\n".join([f"{source}: showing {offset + 1}-{end} of {len(entries)}{more}", *rows])

    def read_evidence(self, ref: str, offset: int) -> str:
        item = self._index.get(self._resolve(ref))
        assert item is not None
        meta = ", ".join(f"{key}={value}" for key, value in item.meta.items() if value)
        header = f"ref: {item.ref}\ntitle: {item.title}\ntime: {item.timestamp:%Y-%m-%d %H:%M}"
        end = offset + READ_CHARS
        page = item.text[offset:end]
        if not page:
            raise ToolError(f"No text at offset {offset}; '{ref}' has {len(item.text)} characters.")
        if end < len(item.text):
            page += f"\n…[{len(item.text) - end} characters left; next offset {end}]"
        return f"{header}\nmeta: {meta}\n\n{page}"

    def _resolve(self, name: str) -> str:
        """The one collected ref ``name`` stands for. Models sometimes drop the source before the
        colon; a name that fits several documents is refused rather than guessed."""
        matches = self._index.matches(name)
        if not matches:
            raise ToolError(f"Unknown ref '{name}'. Use list_evidence to find refs.")
        if len(matches) > 1:
            raise ToolError(f"'{name}' fits several refs; use one of: {', '.join(matches)}")
        return matches[0]

    def visible_items(self, statuses: list[ItemStatus] | None) -> list[Item]:
        return [
            item
            for item in self._store.items(statuses)
            if any(self._in_scope(ref) for ref in item.evidence_refs)
        ]

    def list_items(self, status: str) -> str:
        items = self.visible_items(None if status == "all" else [ItemStatus(status)])
        if not items:
            return f"No items with status '{status}'."
        # The agent only needs an automatic item's title, to avoid recording it again; its id and
        # refs would be resent in every later step for nothing.
        return "\n".join(
            f"auto | {item.title}"
            if item.tracked
            else " | ".join(
                (item.id, item.kind, item.status, item.title, ", ".join(item.evidence_refs))
            )
            for item in items
        )

    def record_item(
        self, kind: str, title: str, detail: str, evidence_refs: list[str], item_id: str
    ) -> str:
        unknown = [ref for ref in evidence_refs if not self._index.matches(ref)]
        if not evidence_refs or unknown:
            raise ToolError(
                "Every item must cite evidence collected in this run. "
                f"Unknown refs: {', '.join(unknown) or '(none given)'}"
            )
        evidence_refs = [self._resolve(ref) for ref in evidence_refs]
        if not item_id:
            item = self._store.add_item(
                ItemKind(kind), _title(title), detail.strip(), evidence_refs
            )
            return f"Added item {item.id}."
        existing = self._store.item(item_id)
        if existing is None:
            raise ToolError(f"No item '{item_id}'. Omit item_id to add a new item.")
        if existing.tracked:
            raise ToolError(_TRACKED.format(id=item_id))
        # A snoozed item takes the new evidence but returns on the day the user chose.
        snoozed = existing.status is ItemStatus.SNOOZED
        if not snoozed:
            self._refuse_decided(existing)
        self._store.update_item(
            item_id,
            title=_title(title),
            detail=detail.strip(),
            add_evidence=evidence_refs,
            status=None if snoozed else ItemStatus.OPEN,
            expected=existing.status,
        )
        return f"Updated item {item_id}."

    def resolve_item(self, item_id: str, status: str, reason: str) -> str:
        existing = self._store.item(item_id)
        if existing is None:
            raise ToolError(f"No item '{item_id}'.")
        if existing.tracked:
            raise ToolError(_TRACKED.format(id=item_id))
        self._refuse_decided(existing)
        if not reason.strip():
            raise ToolError("Give the reason: what in the evidence shows it.")
        self._store.update_item(
            item_id,
            status=ItemStatus(status),
            resolution=reason.strip(),
            expected=existing.status,
        )
        return f"Item {item_id} marked {status}."

    @staticmethod
    def _refuse_decided(item: Item) -> None:
        if item.status in _DECIDED:
            raise ToolError(
                f"The developer decided that item {item.id} {_DECIDED[item.status]}. "
                "Leave it as it is and do not add it again."
            )

    def search_commits(self, repo: str, text: str, days: int) -> str:
        if self._git is None:
            raise ToolError("Git is not configured.")
        path = self._known_repos().get(repo)
        if path is None:
            raise ToolError(f"Unknown repo '{repo}'. Known: {', '.join(self._known_repos())}")
        try:
            commits = self._git.commits(path, datetime.now(UTC) - timedelta(days=days))
        except GitError as exc:
            raise ToolError(str(exc)) from exc
        needle = text.casefold()
        hits = [commit for commit in commits if needle in commit.subject.casefold()]
        if not hits:
            return f"No commit in {repo} during the last {days} days mentions '{text}'."
        return "\n".join(
            f"{c.sha[:9]} | {c.date:%Y-%m-%d} | {c.author} | {c.subject}" for c in hits
        )

    def _known_repos(self) -> dict[str, Path]:
        if self._repos is None:
            git = self._git
            self._repos = (
                {} if git is None else {git.display_name(p): p for p in git.repositories()}
            )
        return self._repos


def _title(text: str) -> str:
    return text.strip()[:120]
