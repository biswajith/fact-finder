"""The wording the write-up and table writers share: the rule on the bid team's changes, and how a change reads."""

from __future__ import annotations

from collections.abc import Callable

from ..domain.records import Rec, recs, text
from ..domain.units import kind_of_id
from ..text.templates import load
from .fingerprint import Change, one_line

CHANGES = load("fact_extractor.summaries", "prompts/changes.md")


def from_picture(f: Rec) -> bool:
    """Whether the fact was read off a picture: one of its citations is a reading unit (`p4.f1.3`)."""
    return any(kind_of_id(text(c, "id")) == "reading" for c in recs(f, "citations"))


def change_text(c: Change, name: Callable[[str], str]) -> str:
    """What a change says, with the facts it is about named by `name` (the fact's number, or its ID):
    "Award date: now 2027-01-02, was 2027-01-08 (facts 9)"."""
    about = ", ".join(name(i) for i in c.fact_ids)
    said = f"{c.title}: now {one_line(c.now)}, was {one_line(c.was)}" if c.kind == "value" and c.was else (
        f"{c.title}: now {one_line(c.now)}" if c.kind == "value" else f"{c.title}: chose {one_line(c.now)}")
    return f"{said} (facts {about}{f'; settled by the conflict {one_line(c.conflict)}' if c.conflict else ''})"
