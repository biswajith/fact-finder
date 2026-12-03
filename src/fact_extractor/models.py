"""Names the harness's `unit_facts` skill imports (docs/DECISIONS.md section 18, row 8, harness contract): `CATEGORIES`, `FLAGS`,
`Usage`, and the `Anchor` and `TaggedDocument` that `api.document_from_units` returns. Nothing else lives here; the pipeline's own types are in
`domain/`."""

from __future__ import annotations

from dataclasses import dataclass

from .domain import CATEGORIES, FLAGS, Kind, Usage
from .domain.records import Rec

__all__ = ["Anchor", "CATEGORIES", "FLAGS", "Kind", "TaggedDocument", "Usage"]


@dataclass(frozen=True)
class Anchor:
    """One tagged unit of the source document. The model never sees this."""

    doc_id: str
    id: str
    page: int
    page_label: str
    section: str
    text: str
    bbox: tuple[float, float, float, float] | None
    kind: Kind
    speaker: str = ""  # who said it (transcripts); "" elsewhere
    side: str = ""  # "buyer", "ours", "other", "unknown" or "" (not a spoken source)

    def citation(self) -> Rec:
        out: Rec = {
            "doc_id": self.doc_id, "id": self.id, "page": self.page, "page_label": self.page_label, "section": self.section,
            "text": self.text, "bbox": list(self.bbox) if self.bbox else None,
        }
        if self.speaker:
            out["speaker"] = self.speaker
        if self.side:
            out["side"] = self.side
        return out


@dataclass
class TaggedDocument:
    doc_id: str
    anchors: dict[str, Anchor]  # insertion order = document order
    tagged_text: str
    page_count: int

    def ids_on_page(self, page: int) -> list[str]:
        return [a.id for a in self.anchors.values() if a.page == page]
