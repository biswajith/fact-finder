"""The level of a fact: how much its source counts. From the document or the speaker's side, never from the model."""

from __future__ import annotations

import dataclasses

from ..domain.records import Rec, items, recs, text
from ..domain.types import Json, UnitId
from ..domain.units import Tagged, Unit
from ..playbooks import Playbook
from .manifest import Speaker

BUYER_ADVISER = "other-buyer"  # the side written on the units of an `other` speaker who acts for the buyer


def level_of(pb: Playbook, sides: list[str]) -> tuple[int, list[str]]:
    """The level of a fact and the flags its sources add, from the sides of the units it cites.

    1 a buyer document, 2 the buyer on a call (the buyer's adviser too), 3 our side on a call, 4 deal notes: a document
    has its playbook's level. For a call: 2 when any cited unit is the buyer's, else 3. An `other` side is neither the
    buyer nor ours and is clear; an `unknown` side is not decided, so a fact with `unknown` units and none of the
    buyer's or ours is `unclear`; units of both the buyer and ours add `both-sides`."""
    if pb.level != "by speaker":
        return int(pb.level), []
    s = {"buyer" if x == BUYER_ADVISER else x for x in sides}
    added = []
    if {"buyer", "ours"} <= s:
        added.append("both-sides")
    if not s & {"buyer", "ours"} and ("unknown" in s or s <= {""}):
        added.append("unclear")
    return (2 if "buyer" in s else 3), added


def apply_levels(record: Rec, pb: Playbook) -> Rec:
    """Set `level` on a fact record and the flags its sources add. A fact with units of both sides shows the source's
    words: no one side's statement stands for both. Safe to apply twice."""
    level, added = level_of(pb, [text(c, "side") for c in recs(record, "citations")])
    record["level"] = level
    flags = [f for f in items(record, "flags")]
    flags += [f for f in added if f not in flags]
    record["flags"] = flags
    if "both-sides" in added and "source_text" in record:
        record["text"], record["text_from"] = record["source_text"], "rfp"
        record.pop("uses", None)
    return record


def with_said_by(record: Rec) -> Rec:
    """Record who spoke a fact of a call. Written once, when the document is read: `said_by` is the speaker as the cited
    units carry it, when every cited unit has the same non-empty speaker; a fact with units of several speakers, or of
    none, has no `said_by`. Stored only when non-empty."""
    voices = {text(c, "speaker") for c in recs(record, "citations")}
    if len(voices) == 1 and "" not in voices:
        record["said_by"] = voices.pop()
    return record


def show_speaker(record: Rec) -> Rec:
    """Put the recorded speaker in front of a fact's statement, once, when the bid's fact list is built: "Name: text". A
    fact without `said_by` (an old reading, a mixed-speaker or both-sides fact) is left as it is, and so is one whose text
    already begins with the speaker's label (source words of a line that carries it)."""
    said_by = text(record, "said_by")
    if said_by and not text(record, "text").startswith(f"{said_by}:"):
        record["text"] = f"{said_by}: {text(record, 'text')}"
    return record


def citation_level(pb: Playbook, citation: dict[str, Json]) -> int:
    return level_of(pb, [text(citation, "side")])[0]


def with_voices(tagged: Tagged, voices: dict[str, str] | None, speakers: list[Speaker]) -> Tagged:
    """`tagged` with each unit's speaker and side from the document's voices and confirmed speakers. An adviser who acts
    for the buyer speaks for the buyer: their units count as the buyer's (level 2). Another party's units name its
    organisation, so a reader sees whose words they are."""
    said = voices or {}
    sides = {s.name: BUYER_ADVISER if s.side == "other" and s.acts_for == "buyer" else s.side for s in speakers}
    shown = {s.name: f"{s.name} ({s.organisation})" for s in speakers if s.side == "other" and s.organisation}
    anchors: dict[UnitId, Unit] = {}
    for uid, unit in tagged.anchors.items():
        name = said.get(str(uid))
        anchors[uid] = dataclasses.replace(unit, speaker=shown.get(name, name), side=sides.get(name, "unknown")) if name else unit
    return dataclasses.replace(tagged, anchors=anchors)
