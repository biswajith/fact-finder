"""Who said it: for each fact of a conflict, the side that spoke, in a sentence a reader can use. Derived from the facts' citations
and the manifest, never stored, so a conflict's own words (`conflicts.json`) do not change."""

from __future__ import annotations

from collections.abc import Sequence

from ..bid.labels import name_of
from ..bid.manifest import BidDocument, Manifest
from ..domain.records import Rec, number, recs, strs, text
from ..domain.types import Json
from .replay import State

SIDE_WORDS = {"buyer": "The buyer said this on", "ours": "Our side said this on"}


def _confirmed_side(doc: BidDocument | None, speaker: str) -> str:
    """The side the user confirmed for a speaker of the call, "" when the speakers were not confirmed or none matches. The
    model's `proposed` side does not count."""
    if doc is None or not doc.speakers_confirmed or not speaker:
        return ""
    found = next((s for s in doc.speakers if speaker in (s.id, s.name)), None)
    return found.side if found is not None else ""


def _said(level: int, label: str, *, speaker: str, side: str) -> str:
    if level == 4:
        return "From our internal deal notes"
    if level not in (2, 3):
        return ""
    who = f" ({speaker})" if speaker else ""
    return f"{SIDE_WORDS[side]} {label}{who}" if side in SIDE_WORDS else f"Someone on {label} said this{who}"


def voice(fact: Rec, docs: Sequence[BidDocument]) -> Rec:
    """`{fact_id, doc_no, doc_label, level, speaker, side, said}` for one fact."""
    doc = next((d for d in docs if d.no == number(fact, "doc_no")), None)
    cite = next((c for c in recs(fact, "citations") if text(c, "speaker")), {})
    speaker, level = text(cite, "speaker"), number(fact, "level")
    side = _confirmed_side(doc, speaker)
    label = name_of(doc) if doc is not None else text(fact, "doc_id")
    return {"fact_id": text(fact, "fact_id"), "doc_no": number(fact, "doc_no"), "doc_label": label, "level": level,
            "speaker": speaker, "side": side, "said": _said(level, label, speaker=speaker, side=side)}


def _page(fact: Rec) -> str:
    """The page of a fact's first citation, as the document numbers it; "" for a fact with no citation."""
    cites = recs(fact, "citations")
    if not cites:
        return ""
    page = cites[0].get("page")
    return text(cites[0], "page_label") or (str(page) if isinstance(page, int) else "")


def _section(fact: Rec) -> str:
    """The section heading of a fact's first citation; "" when it has no citation or the citation names no section."""
    cites = recs(fact, "citations")
    return text(cites[0], "section") if cites else ""


def sources(found: Sequence[Rec], state: State) -> list[Rec]:
    """For each voice whose fact is still in the bid: its document, page, section, quoted text and who said it (what a conflict card shows)."""
    out: list[Rec] = []
    for v in found:
        fact = state.get(text(v, "fact_id"))
        if fact is not None:
            out.append({"fact_id": v["fact_id"], "doc_no": v["doc_no"], "doc_label": v["doc_label"], "page": _page(fact),
                        "section": _section(fact),
                        "text": text(fact, "text"), "said": v["said"]})
    return out


def sides(conflict: Rec, found: Sequence[Rec], state: State) -> list[Rec]:
    """The sides of a contradiction inside a document (a conflict of kind `source`): each side's words and its places, one for each
    unit that states it (document, section, page as the document numbers it, the quoted words, the unit's ID). Empty for any other
    conflict, and for a Q fact stored before sides."""
    ids = strs(conflict, "fact_ids")
    fact = state.get(ids[0]) if text(conflict, "kind") == "source" and ids else None
    if fact is None:
        return []
    label = next((text(v, "doc_label") for v in found if text(v, "fact_id") == text(fact, "fact_id")), "")
    cites = {text(c, "id"): c for c in recs(fact, "citations")}
    out: list[Rec] = []
    for side in recs(fact, "sides"):
        places: list[Json] = [
            {"doc_label": label, "section": text(c, "section"), "page": text(c, "page_label") or str(c.get("page") or ""),
             "text": text(c, "text"), "unit_id": uid}
            for uid in strs(side, "ids") if (c := cites.get(uid)) is not None
        ]
        out.append({"text": text(side, "text"), "places": places})
    return out


def voices(conflict: Rec, state: State, manifest: Manifest) -> list[Rec]:
    """One voice for each fact of the conflict that is still in the bid, in the conflict's order."""
    found = [f for i in strs(conflict, "fact_ids") if (f := state.get(i)) is not None]
    return [voice(f, manifest.documents) for f in found]


__all__ = ["sides", "sources", "voice", "voices"]
