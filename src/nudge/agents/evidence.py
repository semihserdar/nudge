"""In-memory index of the evidence collected for one run.

Agents never receive all evidence in their prompt. They get counts, list short previews page by
page and read the full text of only what looks relevant; the index serves those tools.
"""

from __future__ import annotations

from collections.abc import Iterable
from unicodedata import normalize

from nudge.domain import Evidence, SourceKind


class EvidenceIndex:
    def __init__(self, evidence: Iterable[Evidence] = ()) -> None:
        self._by_ref: dict[str, Evidence] = {}
        self.add_all(evidence)

    def add_all(self, evidence: Iterable[Evidence]) -> None:
        for item in evidence:
            self._by_ref[item.ref] = item

    def __len__(self) -> int:
        return len(self._by_ref)

    def __contains__(self, ref: object) -> bool:
        return ref in self._by_ref

    def get(self, ref: str) -> Evidence | None:
        return self._by_ref.get(ref)

    def matches(self, name: str) -> list[str]:
        """Refs ``name`` may stand for: itself, or every ref it equals once the source, the number
        of the source (``@4``) or the ``.md`` at the end is left out."""
        if name in self._by_ref:
            return [name]
        wanted = _bare(name)
        found = []
        for ref in self._by_ref:
            tag, _, path = _bare(ref).partition(":")
            if wanted in (path, f"{tag}:{path}", f"{tag.partition('@')[0]}:{path}"):
                found.append(ref)
        return found

    def of_source(self, source: SourceKind) -> list[Evidence]:
        return sorted(
            (item for item in self._by_ref.values() if item.source is source),
            key=lambda item: item.timestamp,
        )

    def of_tag(self, tag: str) -> list[Evidence]:
        """The evidence of one source, where ``of_source`` joins all sources of a kind."""
        return sorted(
            (item for item in self._by_ref.values() if item.tag == tag),
            key=lambda item: item.timestamp,
        )

    def counts(self) -> dict[SourceKind, int]:
        counts = dict.fromkeys(SourceKind, 0)
        for item in self._by_ref.values():
            counts[item.source] += 1
        return counts


def _bare(name: str) -> str:
    return normalize("NFC", name.strip()).removesuffix(".md")
