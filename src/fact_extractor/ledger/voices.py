"""Who said it: for each fact of a conflict, the side that spoke, in a sentence a reader can use. Derived from the facts' citations
and the manifest, never stored, so a conflict's own words (`conflicts.json`) do not change."""

from __future__ import annotations

from collections.abc import Sequence

from ..bid.labels import name_of
from ..bid.manifest import BidDocument, Manifest
from ..domain.records import Rec, number, recs, strs, text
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


def voices(conflict: Rec, state: State, manifest: Manifest) -> list[Rec]:
    """One voice for each fact of the conflict that is still in the bid, in the conflict's order."""
    found = [f for i in strs(conflict, "fact_ids") if (f := state.get(i)) is not None]
    return [voice(f, manifest.documents) for f in found]


__all__ = ["voice", "voices"]
