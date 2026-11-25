"""Typed library entry point: label a caller's own units and get typed facts back.

The caller supplies units of text it already has (sentences, headings, table rows, list
items), with its own keys. The extractor gives each unit a short ID of its own, runs the
unit-labelling pipeline (extract/, the one `fact-extractor extract` runs) and returns facts
that cite the caller's keys. Nothing is read from or written to disk.

    from fact_extractor.api import SourceUnit, label_units
    result = await label_units("rfp-1", units, client, votes=3)
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from .. import playbooks
from ..domain.units import SourceUnit as SourceUnit
from ..domain.units import Tagged
from ..extract import Config, Job, extract
from ..llm import LLMClient
from ..models import Anchor, TaggedDocument
from ..read.source import MAX_UNITS_PER_PAGE, number_units
from ..read.tag import tag

_STATUSES: tuple[Literal["valid", "needs_review", "conflict"], ...] = ("valid", "needs_review", "conflict")


@dataclass(frozen=True)
class LabelledFact:
    category: str  # one of models.CATEGORIES
    text: str
    unit_keys: tuple[str, ...]  # the units it cites, main unit first
    flags: tuple[str, ...]
    status: Literal["valid", "needs_review", "conflict"]
    problems: tuple[str, ...]
    conflicts_with: tuple[int, ...]  # indexes of contradiction facts in the same result


@dataclass(frozen=True)
class LabelResult:
    facts: tuple[LabelledFact, ...]
    calls: int
    failed_calls: tuple[str, ...]
    input_tokens: int
    output_tokens: int


def _tagged_units(doc_id: str, units: Sequence[SourceUnit]) -> tuple[Tagged, dict[str, str]]:
    doc, id_to_key = number_units(doc_id, units)
    return tag(doc), {str(k): v for k, v in id_to_key.items()}


def _to_tagged_document(tagged: Tagged) -> TaggedDocument:
    """The `TaggedDocument` (with `Anchor`s) of a tagged document: the form the library API has always returned."""
    anchors = {
        u.id: Anchor(tagged.doc_id, u.id, u.page, u.page_label, u.section, u.text, u.bbox, u.kind, u.speaker, u.side)
        for u in tagged.anchors.values()
    }
    return TaggedDocument(tagged.doc_id, {str(k): v for k, v in anchors.items()}, tagged.text, tagged.pages)


def document_from_units(doc_id: str, units: Sequence[SourceUnit]) -> tuple[TaggedDocument, dict[str, str]]:
    """Tagged text and anchors for `units`, and the map from short ID to the caller's key.

    One unit is one anchor: the text is never split (as tag_pages splits sentences) or merged.
    Units with no text are skipped. Units are taken in the order given; each run of units on
    the same `page` is one page, and a long run is cut into pages of MAX_UNITS_PER_PAGE. The
    short IDs use that page number (p3.7, p3.h1, p3.t1r2); the anchor's `page` is the same
    number, its `page_label` and `section` are the caller's.
    """
    tagged, id_to_key = _tagged_units(doc_id, units)
    return _to_tagged_document(tagged), id_to_key


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _texts(value: object) -> list[str]:
    return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []


def _mappings(value: object) -> list[Mapping[str, object]]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def _int(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


async def label_units(
    doc_id: str, units: Sequence[SourceUnit], client: LLMClient, *, votes: int = 3
) -> LabelResult:
    """Run the unit-labelling pipeline over `units` with the caller's model client.

    The pipeline and its settings are those of `fact-extractor extract` (extract.Config with
    `votes` labelling passes). A model call that fails is retried once and then recorded in
    `failed_calls`; it does not raise.
    """
    doc, id_to_key = _tagged_units(doc_id, units)
    if not doc.anchors:
        return LabelResult((), 0, (), 0, 0)
    run = await extract(doc, playbooks.load("rfp"), client, job=Job(doc_id, Config(votes=votes)))

    records: list[Mapping[str, object]] = [r for r in run.facts]
    index_of = {_text(r.get("fact_id")): n for n, r in enumerate(records)}
    facts: list[LabelledFact] = []
    for r in records:
        keys: list[str] = []
        problems = _texts(r.get("problems"))
        for c in _mappings(r.get("citations")):
            key = id_to_key.get(_text(c.get("id")))
            if key is None:
                if "cited an unknown unit" not in problems:
                    problems.append("cited an unknown unit")
            elif key not in keys:
                keys.append(key)
        status = _text(r.get("status"))
        status = status if status in _STATUSES else "needs_review"
        if not keys:
            status = "needs_review"
        conflicts = tuple(index_of[f] for f in _texts(r.get("conflicts")) if f in index_of)
        facts.append(
            LabelledFact(
                category=_text(r.get("category")),
                text=_text(r.get("text")),
                unit_keys=tuple(keys),
                flags=tuple(_texts(r.get("flags"))),
                status="valid" if status == "valid" else ("conflict" if status == "conflict" else "needs_review"),
                problems=tuple(problems),
                conflicts_with=conflicts,
            )
        )

    calls = _mappings(run.report.get("calls"))
    input_tokens = sum(_int(_as_map(c.get("usage")).get("input_tokens")) for c in calls)
    return LabelResult(
        facts=tuple(facts),
        calls=len(calls),
        failed_calls=tuple(_texts(run.report.get("failed_calls"))),
        input_tokens=input_tokens,
        output_tokens=_int(run.report.get("output_tokens")),
    )


def _as_map(value: object) -> Mapping[str, object]:
    return value if isinstance(value, dict) else {}
