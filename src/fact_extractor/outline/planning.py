"""What to write in each part (the old step 5 of the outline). Kept for the content-outline tool; the proposal outline does not call it (docs/outline-proposal-only-spec.md).

What the model is shown for one part (`plan_input`: the part and what it is for, the statements that score it or the whole
response, the items answered here in full and those only mentioned here because they are answered in full in another part, and the
customer's instructions for it when there are any) and the strict check of its plan (`check_plan`: the list of faults is sent back
on the ask-again; nothing is repaired in code).
"""

from __future__ import annotations

import collections
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field

from ..domain.records import Rec, items, sub, text
from ..domain.types import Json
from .gather import Entry, one_line
from .shaping import FormRows, item_line, labels_of, rows_lines

PLAN_AT_ONCE = 6  # parts planned at the same time
GUIDANCE_HEAD = "THE CUSTOMER'S INSTRUCTIONS FOR THIS PART (id | their words)"  # only when the part has some


def headings_block(headings: Sequence[Rec]) -> str:
    return "\n".join(f"{h['ref']} | d{h['doc_no']} | p{h['page']} | {h['title']}" for h in headings)


@dataclass(frozen=True)
class PlanView:
    """What the planning step is shown of one part: the part, its items, the statements that score it, and its context."""

    part: Rec
    entries: Sequence[Entry] = ()  # the items answered here in full
    also: Sequence[Entry] = ()  # the items only mentioned here
    main_at: Mapping[str, str] = field(default_factory=dict)  # label of an item only mentioned here -> its main place, in words
    criteria: Sequence[Entry] = ()  # the evaluation statements that score this part
    whole: Sequence[Entry] = ()  # the evaluation statements that score the whole response
    group: Rec | None = None
    rules: Sequence[Entry] = ()  # the items placed at the part's group
    returned: Sequence[Rec] = ()  # [{"name", "purpose"}] of the files the part is returned as
    rows: FormRows | None = None  # the rows of the buyer's tables the part is sent back as
    guidance: Sequence[tuple[str, str]] = ()  # (id, the customer's words) of the instructions the part's plan follows


def plan_line(x: Entry) -> str:
    """One item as the planning step reads it; a pass/fail condition that is also a requirement says so (the requirement is not shown)."""
    line = item_line(x)
    if x.item.list == "gate" and x.twin:
        line = line.replace(f"{x.label} | gate | ", f"{x.label} | pass/fail condition, also requirement {x.twin} | ", 1)
    return line


def _part_head(v: PlanView) -> list[str]:
    part = v.part
    files = "; ".join(text(f, "name") + (f" (for: {text(f, 'purpose')})" if text(f, "purpose") else "") for f in v.returned)
    out = ["THE PART", f"{part['key']} | {part['title']} | {part['kind']}", f"limit: {part.get('limit') or 'none'}",
           *([f"WHAT IT IS FOR: {text(part, 'purpose')}"] if text(part, "purpose") else []),
           *([f"RETURNED AS: {files}"] if files else []),
           *([f"THE BUYER'S WORDS FOR IT: {part['buyer_words']}"] if part.get("buyer_words") else [])]
    if v.guidance:
        out += [GUIDANCE_HEAD, *(f"{iid} | {one_line(words)}" for iid, words in v.guidance)]
    if v.rows is not None:
        out += [f"ROWS OF ITS FORM ({', '.join(v.rows.refs)}, {len(v.rows.rows)} rows):", *rows_lines(v.rows, "  ")]
    return out


def plan_input(v: PlanView, headings: Sequence[Rec]) -> str:
    out = _part_head(v)
    out += ["", "SCORED UNDER (label | text)", *([f"{x.label} | {one_line(x.item.text)}" for x in v.criteria] or ["none"])]
    if v.whole:
        out += ["", "SCORED ACROSS THE WHOLE RESPONSE (label | text; for context, cite them in must_show only)"]
        out += [f"{x.label} | {one_line(x.item.text)}" for x in v.whole]
    out += ["", "ITEMS ANSWERED HERE IN FULL (label | kind | the heading it comes from | text)", *([plan_line(x) for x in v.entries] or ["(none)"])]
    out += ["", "ALSO MENTIONED HERE (label | kind | the heading it comes from | text | answered in full at)"]
    out += [f"{plan_line(x)} | {v.main_at.get(x.label, 'not known')}" for x in v.also] or ["(none)"]
    out += ["", "THE BUYER'S HEADINGS (ref | document | page | title)", headings_block(headings)]
    if v.group and v.rules:
        out += ["", f"RULES FOR THE WHOLE OF {v.group.get('title')} (for context; do not list them as items)"]
        out += [item_line(x) for x in v.rules]
    return "\n".join(out)


def _cited(plan: Rec, rule_labels: Collection[str]) -> list[str]:
    """The labels the plan gives as this part's in "must_show" (a rule label of the group may be cited there)."""
    cited: list[str] = []
    for m in items(plan, "must_show"):
        mine = labels_of(m.get("labels")) if isinstance(m, dict) else []
        cited += [x for x in mine if x not in rule_labels]
    return cited


def _split_faults(split: Rec, part_labels: Sequence[str], part_kind: str, *, sub_labels: list[str], level: list[str]) -> list[str]:
    faults: list[str] = []
    if split.get("decision") == "split":
        if part_kind in ("attachment", "table"):
            faults.append(f"a {part_kind} was split")
        count = collections.Counter(sub_labels + level)
        lost = [x for x in part_labels if count[x] == 0]
        if lost:
            faults.append(f"lost in split (in no subsection and not at part level): {', '.join(lost)}")
        twice = sorted(x for x, n in count.items() if n > 1)
        if twice:
            faults.append(f"in more than one place of the split: {', '.join(twice)}")
        crit_in_sub = [x for x in sub_labels if x.startswith("C")]
        if crit_in_sub:
            faults.append(f"criterion in a subsection: {', '.join(crit_in_sub)}")
    elif split.get("decision") != "no split":
        faults.append(f"split decision {split.get('decision')!r} is neither split nor no split")
    return faults


def check_plan(plan: Rec, part_labels: Sequence[str], part_kind: str, *, rule_labels: Collection[str] = ()) -> list[str]:
    """Own labels are the part's evaluation statements and the items answered or mentioned in it; rule labels (placed at its group,
    or statements that score the whole response) may be cited in must_show only."""
    own = set(part_labels)
    faults: list[str] = []
    listed: list[Json] = [r.get("label") for r in items(plan, "items") if isinstance(r, dict)]
    listed_labels = [x for x in listed if isinstance(x, str)]
    split = sub(plan, "split")
    sub_labels = [x for s in items(split, "subsections") if isinstance(s, dict) for x in labels_of(s.get("labels"))]
    level = labels_of(split.get("at_part_level"))
    cited = _cited(plan, rule_labels) + listed_labels + sub_labels + level
    foreign = sorted(set(x for x in cited if x not in own))
    if foreign:
        faults.append(f"cites labels that are not this part's: {', '.join(foreign)}")
    crit_listed = sorted(x for x in listed_labels if x.startswith("C"))
    if crit_listed:
        faults.append(f"criterion given an entry in 'items': {', '.join(crit_listed)}")
    omitted = [x for x in part_labels if x not in listed and not x.startswith("C")]
    if omitted:
        faults.append(f"items omitted from 'items': {', '.join(omitted)}")
    return faults + _split_faults(split, part_labels, part_kind, sub_labels=sub_labels, level=level)
