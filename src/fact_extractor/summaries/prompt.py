"""The summary prompts: BRIEF for the sections with fixed rows, and one for key dates (one row per event).

The wording is the extraction's own (it moved here when BRIEF left the per-document extraction), plus the web's rule on
figures. The facts are numbered; the model cites them by number.
"""

from __future__ import annotations

from collections.abc import Sequence

from ..domain.ids import prompt_hash
from ..domain.records import Rec, recs, text
from ..domain.units import kind_of_id
from ..text.templates import fill, load
from .sections import Section

FROM_PICTURE = " (from a picture)"
SHOWN_PICTURES = load("fact_extractor.summaries", "prompts/shown-pictures.md")

KEEP_FIGURES = load("fact_extractor.summaries", "prompts/keep-figures.md")
_ROWS = load("fact_extractor.summaries", "prompts/rows-system.md", slots=("about", "rows", "guide", "count"))
_DECISIONS = load("fact_extractor.summaries", "prompts/decisions.md")


def brief_system(sec: Section) -> str:
    """The extraction's summary prompt for a section with fixed rows."""
    rows = "\n".join(f"{name}|text|fact numbers" for name, _ in sec.rows)
    guide = "\n".join(f"- {name}: {what}" for name, what in sec.rows)
    return fill(_ROWS, about=sec.about, rows=rows, guide=guide, count=str(len(sec.rows)))


def system_for(spec: Section) -> str:
    """The system prompt of a section: the fixed-rows prompt and the rule on figures, or the key-dates prompt."""
    return DATES_SYSTEM if spec.key == "dates" else brief_system(spec) + "\n" + KEEP_FIGURES + "\n" + SHOWN_PICTURES


DATES_SYSTEM = load("fact_extractor.summaries", "prompts/dates-system.md")


def summary_prompt(spec: Section) -> str:
    """Which wording a section is written with: its system prompt and the user message's frame, decisions included."""
    return prompt_hash(system_for(spec), user_message([], ["a decision"]))


def from_picture(f: Rec) -> bool:
    """Whether the fact was read off a picture: one of its citations is a reading unit (`p4.f1.3`)."""
    return any(kind_of_id(text(c, "id")) == "reading" for c in recs(f, "citations"))


def brief_task(facts: Sequence[Rec]) -> str:
    lines = "\n".join(f"{n}|{text(f, 'text').replace('|', '/')}{FROM_PICTURE if from_picture(f) else ''}"
                      for n, f in enumerate(facts, start=1))
    return f"TASK BRIEF\n\n{lines}"


def user_message(facts: Sequence[Rec], decided: Sequence[str]) -> str:
    """The numbered facts of the section, and the customer's decisions on conflicts, given as data."""
    out = brief_task(facts)
    if decided:
        lines = "\n".join("decision: " + " ".join(d.split()) for d in decided)
        out += "\n\n" + _DECISIONS + "\n" + lines
    return out
