"""The summary sections: which facts each is written from and the rows it always has.

Every section has fixed rows, always the same and in the same order, so the screen has the same shape for every RFP. A fact
joins a section by its category, by its second category (`also`) or, for clarifications, by the `unclear` flag. A deleted fact
and a replaced one never do. Key dates has no fixed rows: the model writes one row per event.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ..domain.records import Rec, strs, text
from ..text.templates import PromptFileError, load_sections


@dataclass(frozen=True)
class Section:
    key: str
    title: str
    codes: tuple[str, ...]  # the facts the summary is written from, by their category or second category
    about: str
    rows: tuple[tuple[str, str], ...]  # (row name, what goes in it)
    unclear_too: bool = False  # also give it the facts flagged unclear, whatever their code


_KEYS = ("buyer", "submission", "gates", "scoring", "questions", "contract", "requirements", "dates")
# What a section is about and what goes in each row are prompt words (prompts/sections.md: an `about: ...` line, then
# `<row name>: <what goes in it>`). The row names are also read by the parser, so the code names them and the file must
# give the same ones, in the same order.
_WORDS = load_sections("fact_extractor.summaries", "prompts/sections.md", names=_KEYS)


def _section(key: str, title: str, codes: tuple[str, ...], *, rows: tuple[str, ...], unclear_too: bool = False) -> Section:
    about, *guides = _WORDS[key].split("\n")
    said = dict(g.split(": ", 1) for g in guides)
    if not about.startswith("about: ") or list(said) != list(rows):
        raise PromptFileError(f"prompts/sections.md ## {key}: rows {list(said)}, the code names {list(rows)}")
    return Section(key, title, codes, about.removeprefix("about: "), tuple((r, said[r]) for r in rows), unclear_too)


BRIEF_SECTIONS = (
    _section("buyer", "Buyer information", ("B", "PRIORITY", "BUDGET"), rows=(
        "Buyer", "Solicitation", "What they are buying", "Why", "Scale", "Current situation", "Contacts")),
    _section("submission", "Submission instructions", ("S", "D"), rows=(
        "Deadline", "How to submit", "Format", "What to include", "Required forms", "Questions")),
    _section("gates", "Go/no-go gates", ("G", "X"), rows=("Who may bid", "Experience required", "Before the deadline", "Rejected if")),
    _section("scoring", "Scoring criteria", ("E", "DECIDER"), rows=("Method", "Criteria", "Price", "Stages", "Who decides")),
    _section("questions", "Clarifications", ("Q", "QUESTION"), rows=("Contradictions", "Unclear points"), unclear_too=True),
)

# The sections the web page adds. Like the others, they are written as part of reading a bid.
CONTRACT = _section("contract", "Contract terms and risks", ("C",), rows=(
    "Term and renewal", "Pricing and payment", "Insurance and bonds", "Liability and indemnity", "Termination", "Other risks"))
REQUIREMENTS = _section("requirements", "Requirements", ("R",), rows=(
    "Scope of work", "Mandatory requirements", "Technical requirements", "Deliverables", "Staffing and key personnel",
    "Other requirements"))
# Key dates has no fixed rows: one row per event, which the model finds in the date facts.
DATES = _section("dates", "Key dates", ("D",), rows=())
SECTIONS: tuple[Section, ...] = (*BRIEF_SECTIONS, CONTRACT, REQUIREMENTS, DATES)
BY_KEY = {s.key: s for s in SECTIONS}
ON_READ = tuple(s.key for s in SECTIONS)  # every section is written as part of reading a bid


def is_effective(f: Rec) -> bool:
    return not f.get("deleted") and "replaced" not in strs(f, "flags")


def section_facts(spec: Section, records: Sequence[Rec]) -> list[Rec]:
    """The effective facts of the section, in the order given (document order): those whose category or second category
    (`also`) is one of its codes, and the unclear ones when the section takes them. A fact can be in several sections."""
    return [
        r for r in records
        if is_effective(r) and (text(r, "category") in spec.codes or text(r, "also") in spec.codes
                                or (spec.unclear_too and "unclear" in strs(r, "flags")))
    ]
