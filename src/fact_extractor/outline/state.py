"""What one outline run knows as it goes: what the steps decided so far. `run.py` fills it in step by step; `render.py` reads it to
write the outline as text. Nothing here asks a model."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from ..domain.records import Rec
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
    criteria_problems: list[str] = field(default_factory=list)
    parts: list[Rec] = field(default_factory=list)
    groups: list[Rec] = field(default_factory=list)
    returned: dict[str, list[str]] = field(default_factory=dict)  # part key -> the files it is returned as
    placed: dict[str, Rec] = field(default_factory=dict)  # label -> {"places", "status", "reason"}
    first_faults: Counter[str] = field(default_factory=Counter)  # placing faults of the first ask, by what was wrong
    final_faults: Counter[str] = field(default_factory=Counter)  # and after asking again
    repair: Rec | None = None  # the report of the check and repair stage
    questions: list[Rec] = field(default_factory=list)  # the questions still open
    answers: list[Rec] = field(default_factory=list)  # the customer's answers to the questions of the outlines this one was made from
    answered_from: str = ""  # the ID of the outline the last answer was applied to
    moved: list[str] = field(default_factory=list)  # the labels the repair moved itself
    gone: dict[str, str] = field(default_factory=dict)  # a removed part's key -> the part its items went to
    plans: dict[str, Rec] = field(default_factory=dict)  # part key -> {"plan": the answer or None, "check": [faults left], "first": [faults of the first ask]}
    part_items: dict[str, list[Entry]] = field(default_factory=dict)
    group_rules: dict[str, list[Entry]] = field(default_factory=dict)
    where: dict[str, str] = field(default_factory=dict)  # label -> bucket
    still: list[str] = field(default_factory=list)  # labels with no answer
    totals: dict[str, Rec] = field(default_factory=dict)  # list -> counts per bucket

    @property
    def by_label(self) -> dict[str, Entry]:
        return self.gathered.by_label
