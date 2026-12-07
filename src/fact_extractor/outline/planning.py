"""Step 5 of the outline: what to write in each part.

What the model is shown for one part (`plan_input`) and the strict check of its plan (`check_plan`: the list of faults is sent back
on the ask-again; nothing is repaired in code).
"""

from __future__ import annotations

import collections
from collections.abc import Collection, Sequence

from ..domain.records import Rec, items, sub
from ..domain.types import Json
from .gather import Entry, one_line
from .shaping import item_line, labels_of

PLAN_AT_ONCE = 6  # parts planned at the same time


def headings_block(headings: Sequence[Rec]) -> str:
    return "\n".join(f"{h['ref']} | d{h['doc_no']} | p{h['page']} | {h['title']}" for h in headings)


def plan_input(part: Rec, entries: Sequence[Entry], headings: Sequence[Rec], *, group: Rec | None, rules: Sequence[Entry],
               returned: Sequence[str] = ()) -> str:
    crit = [f"{x.label} | {one_line(x.item.text)}" for x in entries if x.item.list == "criterion"]
    out = ["THE PART", f"{part['key']} | {part['title']} | {part['kind']}", f"limit: {part.get('limit') or 'none'}",
           *([f"RETURNED AS: {'; '.join(returned)}"] if returned else []),
           *([f"THE BUYER'S WORDS FOR IT: {part['buyer_words']}"] if part.get("buyer_words") else []),
           "", "SCORED UNDER (label | text)", *(crit or ["none"]), "",
           "ITEMS PLACED IN IT (label | kind | the heading it comes from | text)"]
    out += [item_line(x) for x in entries]
    if not entries:
        out.append("(none)")
    out += ["", "THE BUYER'S HEADINGS (ref | document | page | title)", headings_block(headings)]
    if group and rules:
        out += ["", f"RULES FOR THE WHOLE OF {group.get('title')} (for context; do not list them as items)"]
        out += [item_line(x) for x in rules]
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
    """Own labels are the items placed in the part; rule labels (placed at its group) may be cited in must_show only."""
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
