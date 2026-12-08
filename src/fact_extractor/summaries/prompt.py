"""The summary prompts: BRIEF for the sections with fixed rows, and one for key dates (one row per event).

The wording is the extraction's own (it moved here when BRIEF left the per-document extraction), plus the web's rule on
figures. The facts are numbered; the model cites them by number.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from ..domain.ids import prompt_hash
from ..domain.records import Rec, is_example, recs, text
from ..domain.units import kind_of_id
from ..text.templates import fill, load
from .fingerprint import Change, one_line
from .sections import Section

FROM_PICTURE = " (from a picture)"
FROM_EXAMPLE = " (an example, not a requirement)"  # a fact flagged `example` (DECISIONS 3.16)
SHOWN_PICTURES = load("fact_extractor.summaries", "prompts/shown-pictures.md")

CHANGES = load("fact_extractor.summaries", "prompts/changes.md")
KEEP_FIGURES = load("fact_extractor.summaries", "prompts/keep-figures.md")
_ROWS = load("fact_extractor.summaries", "prompts/rows-system.md", slots=("about", "rows", "guide", "count"))
CHANGES_HEADING = load("fact_extractor.summaries", "prompts/changes-heading.md")


def brief_system(sec: Section) -> str:
    """The extraction's summary prompt for a section with fixed rows."""
    rows = "\n".join(f"{name}|text|fact numbers" for name, _ in sec.rows)
    guide = "\n".join(f"- {name}: {what}" for name, what in sec.rows)
    return fill(_ROWS, about=sec.about, rows=rows, guide=guide, count=str(len(sec.rows)))


def system_for(spec: Section) -> str:
    """The system prompt of a section: the fixed-rows prompt and the rule on figures, or the key-dates prompt."""
    return DATES_SYSTEM + "\n" + CHANGES if spec.key == "dates" else brief_system(spec) + "\n" + KEEP_FIGURES + "\n" + SHOWN_PICTURES + "\n" + CHANGES


DATES_SYSTEM = load("fact_extractor.summaries", "prompts/dates-system.md")


def summary_prompt(spec: Section) -> str:
    """Which wording a section is written with: its system prompt and the user message's frame, changes included."""
    return prompt_hash(system_for(spec), user_message([], [Change("C1", "value", "k", "t", "n", "w", (), "", "")]))


def from_picture(f: Rec) -> bool:
    """Whether the fact was read off a picture: one of its citations is a reading unit (`p4.f1.3`)."""
    return any(kind_of_id(text(c, "id")) == "reading" for c in recs(f, "citations"))


def fact_line(f: Rec) -> str:
    """A fact's text as the model reads it: marked when it was read off a picture, and when it is only an example."""
    return text(f, "text").replace("|", "/") + (FROM_PICTURE if from_picture(f) else "") + (FROM_EXAMPLE if is_example(f) else "")


def change_text(c: Change, name: Callable[[str], str]) -> str:
    """What a change says, with the facts it is about named by `name` (the brief's number, or the fact's ID):
    "Award date: now 2027-01-02, was 2027-01-08 (facts 9)"."""
    about = ", ".join(name(i) for i in c.fact_ids)
    said = f"{c.title}: now {one_line(c.now)}, was {one_line(c.was)}" if c.kind == "value" and c.was else (
        f"{c.title}: now {one_line(c.now)}" if c.kind == "value" else f"{c.title}: chose {one_line(c.now)}")
    return f"{said} (facts {about}{f'; settled by the conflict {one_line(c.conflict)}' if c.conflict else ''})"


def change_line(c: Change, name: Callable[[str], str]) -> str:
    """A change as the model reads it: ID|what changed|who and when|why."""
    return f"{c.id}|{change_text(c, name)}|{c.by}|{one_line(c.reason)}"


def brief_task(facts: Sequence[Rec]) -> str:
    lines = "\n".join(f"{n}|{fact_line(f)}" for n, f in enumerate(facts, start=1))
    return f"TASK BRIEF\n\n{lines}"


def user_message(facts: Sequence[Rec], changed: Sequence[Change]) -> str:
    """The numbered facts of the section, and the bid team's changes to them, given as data."""
    out = brief_task(facts)
    if changed:
        number = {text(f, "fact_id"): str(n) for n, f in enumerate(facts, start=1)}
        lines = "\n".join(change_line(c, lambda i: number.get(i, i)) for c in changed)
        out += "\n\n" + CHANGES_HEADING + "\n" + lines
    return out
