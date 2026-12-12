"""What one outline run knows as it goes: what the steps decided so far. `run.py` fills it in step by step; `render.py` reads it to
write the outline as text. Nothing here asks a model."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from ..domain.records import Rec, text
from ..matrix.model import WHOLE
from .asking import Asker
from .gather import Entry, Gathered

BUCKETS = ("in_parts", "group", "whole", "left_out", "no_response", "sending", "not_criteria")  # where an item can go, besides "not placed"


@dataclass
class Run:
    about: str
    gathered: Gathered
    asker: Asker
    found: Rec | None = None  # the parts the buyer prescribes (step 1b); None when the step failed
    found_problems: list[str] = field(default_factory=list)
    structure: Rec = field(default_factory=dict)  # the accepted structure answer, updated by the repair
    structure_problems: list[str] = field(default_factory=list)
    parts: list[Rec] = field(default_factory=list)
    groups: list[Rec] = field(default_factory=list)
    returned: dict[str, list[Rec]] = field(default_factory=dict)  # part key -> [{"name", "purpose"}] of the files it is returned as
    part_tables: dict[str, list[str]] = field(default_factory=dict)  # part key -> the T refs of the buyer's tables it is sent back as
    placed: dict[str, Rec] = field(default_factory=dict)  # label -> {"places", "main", "status", "reason"}; an R twin is not here (its G twin is)
    first_faults: Counter[str] = field(default_factory=Counter)  # placing faults of the first ask, by what was wrong
    final_faults: Counter[str] = field(default_factory=Counter)  # and after asking again
    repair: Rec | None = None  # the report of the check and repair stage
    questions: list[Rec] = field(default_factory=list)  # the questions still open
    answers: list[Rec] = field(default_factory=list)  # the customer's answers to the questions of the outlines this one was made from
    answered_from: str = ""  # the ID of the outline the last answer was applied to
    moved: list[str] = field(default_factory=list)  # the labels the repair moved itself
    gone: dict[str, str] = field(default_factory=dict)  # a removed part's key -> the part its items went to
    plans: dict[str, Rec] = field(default_factory=dict)  # part key -> {"plan": the answer or None, "check": [faults left], "first": [faults of the first ask]}
    part_items: dict[str, list[Entry]] = field(default_factory=dict)  # part key -> the items answered there in full (their main place)
    also_items: dict[str, list[Entry]] = field(default_factory=dict)  # part key -> the items only mentioned there (main place elsewhere)
    part_criteria: dict[str, list[Entry]] = field(default_factory=dict)  # part key -> the evaluation statements that score it
    whole_criteria: list[Entry] = field(default_factory=list)  # the evaluation statements that score the whole response
    group_rules: dict[str, list[Entry]] = field(default_factory=dict)  # group key -> the items and statements placed at the group
    where: dict[str, str] = field(default_factory=dict)  # label -> bucket
    still: list[str] = field(default_factory=list)  # labels with no answer
    totals: dict[str, Rec] = field(default_factory=dict)  # list -> counts per bucket
    instructions: list[Rec] = field(default_factory=list)  # the customer's instructions kept with the outline (`instructions.py`)
    planning: Rec = field(default_factory=dict)  # what the outline this one is made again from keeps for its parts, by title (`fields.planning_of`)
    guidance: dict[str, list[Rec]] = field(default_factory=dict)  # part key -> the standing instructions its plan follows, in id order

    @property
    def by_label(self) -> dict[str, Entry]:
        return self.gathered.by_label

    def placement(self, x: Entry) -> Rec | None:
        """Where an item went; an R twin went where its G twin went (it is placed once, as the pass/fail condition)."""
        return self.placed.get(x.twin if x.item.list == "requirement" and x.twin else x.label)

    def place_words(self, k: str) -> str:
        """A place in words: a part or a group with its title ("S3 Pricing"), or the whole response."""
        if k == WHOLE:
            return "the whole response"
        named = next((p for p in [*self.parts, *self.groups] if text(p, "key") == k), None)
        return f"{k} {text(named, 'title')}" if named else k

    def main_words(self, x: Entry) -> str:
        """Where an item is answered in full, in words."""
        return self.place_words(text(self.placement(x) or {}, "main"))
