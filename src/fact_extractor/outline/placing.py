"""Steps 3 and 4 of the outline: where each item is answered.

What the model is shown for a batch of items (`place_input`), the strict check of its answer (`check_placements`: the good
placements and the faults, sent back on the ask-again; nothing is repaired in code) and the bucket an item went to (`bucket`).
A requirement or pass/fail condition with a place has one main place, where it is answered in full; an evaluation statement
(a C item) is placed at the parts it scores and has none.
"""

from __future__ import annotations

import collections
from collections.abc import Collection, Mapping, Sequence

from ..domain.records import Rec, as_list, items, strs
from ..domain.types import Json
from ..matrix.model import WHOLE
from .gather import Entry
from .shaping import FormRows, item_line, parts_block

BATCH = 50  # items asked in one call
NO_PLACE = ("left out", "no response", "sending")  # what a requirement or pass/fail condition with no place may be called
NO_PLACE_C = ("not a criterion",)  # what an evaluation statement with no place may be called
BUCKET_OF_STATUS = {"left out": "left_out", "no response": "no_response", "sending": "sending", "not a criterion": "not_criteria"}
PARTS_HEAD = ("THE PARTS (key | title | kind | limit, then what it is for, what it is returned as and the buyer's words for it where given, "
              "and the rows of its form when they were given)")


def place_line(x: Entry) -> str:
    """One item as the placing step reads it; a pass/fail condition that is also a requirement says so."""
    line = item_line(x)
    if x.item.list == "gate" and x.twin:
        line = line.replace(f"{x.label} | gate | ", f"{x.label} | gate, also requirement {x.twin} | ", 1)
    return f"{line} | {x.hint or 'no place given'}"


def place_input(parts: Sequence[Rec], groups: Sequence[Rec], batch: Sequence[Entry], *, faults: Mapping[str, str] | None = None,
                returned: Mapping[str, Sequence[Rec]] | None = None, rows: Mapping[str, FormRows] | None = None) -> str:
    out = [PARTS_HEAD, parts_block(parts, groups, returned, rows=rows), "",
           "ITEMS (label | kind | the heading it comes from | text | compliance matrix says)"]
    out += [place_line(x) for x in batch]
    if faults:
        out += ["", "FAULTS IN YOUR EARLIER ANSWER (answer again for exactly the labels above, once each):"]
        out += [f"{lab}: {why}" for lab, why in faults.items()]
    return "\n".join(out)


def _status_of(status: Json) -> str:
    """The status as the check reads it: the text when there is some, "" when none was given, else what was given as text."""
    if isinstance(status, str) and status.strip():
        return status
    return "" if status in (None, "") else str(status)


def _main_fault(r: Rec, places: list[str], criterion: bool) -> str:
    """What is wrong with "main": an R or G item with a place names one of its places; a C item names none."""
    m = r.get("main")
    if criterion:
        return "an evaluation statement has no main place: leave main out" if m not in (None, "") else ""
    if places and not (isinstance(m, str) and m.strip()):
        return "main is missing: give the one place in places where the item is answered in full"
    if m not in (None, "") and m not in places:
        return f"main {m!r} is not one of places ({', '.join(places)})"
    return ""


def _judge(r: Rec, ok: Collection[str], kind: str) -> tuple[Rec | None, str]:
    """One answered label of the list `kind` ("criterion" or another): (the good placement, "") or (None, what was wrong)."""
    given = _status_of(r.get("status"))
    if not isinstance(r.get("places"), list) or len(strs(r, "places")) != len(items(r, "places")):
        return None, "places is not a list of words"
    places = strs(r, "places")
    criterion = kind == "criterion"
    fault = _main_fault(r, places, criterion)
    if fault:
        return None, fault
    if not places:
        return _judge_no_place(r, given, criterion)
    bad = [p for p in places if p not in ok]
    if given:
        return None, "a status given together with a place"
    if bad:
        return None, f"not a part or group you were given: {', '.join(str(p) for p in bad)}"
    if WHOLE in places and len(places) > 1:
        return None, "whole given together with another place"
    return {"places": as_list(places), "main": "" if criterion else str(r["main"]), "status": "", "reason": ""}, ""


def _judge_no_place(r: Rec, given: str, criterion: bool) -> tuple[Rec | None, str]:
    """A label with no place: left out, no response or sending (a C item: not a criterion), with a reason."""
    if criterion and given not in NO_PLACE_C:
        return None, f'places is empty but status is {given.strip() or "missing"}, not "not a criterion"'
    if not criterion and given not in NO_PLACE:
        return None, f'places is empty but status is {given.strip() or "missing"}, not "left out", "no response" or "sending"'
    reason = r.get("reason")
    if not (isinstance(reason, str) and reason.strip()):
        return None, f"{given} with no reason"
    return {"places": [], "main": "", "status": given, "reason": reason.strip()}, ""


def check_placements(answer: Json, asked: Sequence[str], *, part_keys: Collection[str], group_keys: Collection[str],
                     criteria: Collection[str] = ()) -> tuple[dict[str, Rec], dict[str, str]]:
    """Return (good: label -> entry, faults: label -> what was wrong). The labels in `criteria` are evaluation statements (C items).
    Nothing is repaired."""
    good: dict[str, Rec] = {}
    faults: dict[str, str] = {}
    ok = {*part_keys, *group_keys, WHOLE}
    rows = answer.get("placements") if isinstance(answer, dict) else None
    if not isinstance(rows, list):
        return good, {lab: "no answer (the placements list is missing)" for lab in asked}
    seen = collections.Counter(r.get("label") for r in rows if isinstance(r, dict))
    for r in rows:
        if not isinstance(r, dict):
            continue
        lab = r.get("label")
        if lab not in asked:
            faults.setdefault(f"?{lab}", "a label that was not asked")
        elif seen[lab] > 1:
            faults[str(lab)] = "answered more than once"
        else:
            entry, fault = _judge(r, ok, "criterion" if lab in criteria else "")
            if entry is None:
                faults[str(lab)] = fault
            else:
                good[str(lab)] = entry
    faults.update({lab: "not answered" for lab in asked if lab not in good and lab not in faults})
    return good, faults


def bucket(places: Sequence[Json], status: str, group_keys: Collection[str]) -> str:
    """Where an item went: parts, group, whole, left_out, no_response, sending or not_criteria."""
    if not places:
        return BUCKET_OF_STATUS[status]
    if places == [WHOLE]:
        return "whole"
    if all(p in group_keys for p in places):
        return "group"
    return "in_parts"
