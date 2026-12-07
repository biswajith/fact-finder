"""Steps 3 and 4 of the outline: where each item is answered.

What the model is shown for a batch of items (`place_input`), the strict check of its answer (`check_placements`: the good
placements and the faults, sent back on the ask-again; nothing is repaired in code) and the bucket an item went to (`bucket`).
"""

from __future__ import annotations

import collections
from collections.abc import Collection, Mapping, Sequence

from ..domain.records import Rec
from ..domain.types import Json
from ..matrix.model import WHOLE
from .gather import Entry
from .shaping import item_line, parts_block

BATCH = 50  # items asked in one call
NO_PLACE = ("left out", "no response", "sending")  # what an item with no place may be called in step 3
BUCKET_OF_STATUS = {"left out": "left_out", "no response": "no_response", "sending": "sending", "not criteria": "not_criteria"}


def place_input(parts: Sequence[Rec], groups: Sequence[Rec], batch: Sequence[Entry], *, faults: Mapping[str, str] | None = None,
                returned: Mapping[str, list[str]] | None = None) -> str:
    out = ["THE PARTS (key | title | kind | limit, then what it is returned as and the buyer's words for it where given)",
           parts_block(parts, groups, returned), "", "ITEMS (label | kind | the heading it comes from | text | compliance matrix says)"]
    for x in batch:
        out.append(item_line(x) + f" | {x.hint or 'no place given'}")
    if faults:
        out += ["", "FAULTS IN YOUR EARLIER ANSWER (answer again for exactly the labels above, once each):"]
        out += [f"{lab}: {why}" for lab, why in faults.items()]
    return "\n".join(out)


def _status_of(status: Json) -> str:
    """The status as the check reads it: the text when there is some, "" when none was given, else what was given as text."""
    if isinstance(status, str) and status.strip():
        return status
    return "" if status in (None, "") else str(status)


def _judge(r: Rec, ok: Collection[str]) -> tuple[Rec | None, str]:
    """One answered label: (the good placement, "") or (None, what was wrong)."""
    places, given = r.get("places"), _status_of(r.get("status"))
    if not isinstance(places, list) or not all(isinstance(p, str) for p in places):
        return None, "places is not a list of words"
    if not places:
        return _judge_no_place(r, given)
    bad = [p for p in places if p not in ok]
    if given:
        return None, "a status given together with a place"
    if bad:
        return None, f"not a part or group you were given: {', '.join(str(p) for p in bad)}"
    if WHOLE in places and len(places) > 1:
        return None, "whole given together with another place"
    return {"places": places, "status": "", "reason": ""}, ""


def _judge_no_place(r: Rec, given: str) -> tuple[Rec | None, str]:
    """A label with no place: it must be left out, no response or sending, with a reason."""
    if given not in NO_PLACE:
        return None, f'places is empty but status is {given.strip() or "missing"}, not "left out", "no response" or "sending"'
    reason = r.get("reason")
    if not (isinstance(reason, str) and reason.strip()):
        return None, f"{given} with no reason"
    return {"places": [], "status": given, "reason": reason.strip()}, ""


def check_placements(answer: Json, asked: Sequence[str], *, part_keys: Collection[str],
                     group_keys: Collection[str]) -> tuple[dict[str, Rec], dict[str, str]]:
    """Return (good: label -> entry, faults: label -> what was wrong). Nothing is repaired."""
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
            entry, fault = _judge(r, ok)
            if entry is None:
                faults[str(lab)] = fault
            else:
                good[str(lab)] = entry
    for lab in asked:
        if lab not in good and lab not in faults:
            faults[lab] = "not answered"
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
