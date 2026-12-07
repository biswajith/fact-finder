"""Shared by the tests of the whole outline run: a model that answers the steps from what it is shown, on the made-up bid of outlinekit."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path

from outlinekit import make_bid

from fact_extractor.domain.records import Rec
from fact_extractor.ledger import Ledger
from fact_extractor.llm.scripted import Scripted
from fact_extractor.matrix import View
from fact_extractor.outline.run import make_outline
from fact_extractor.outline.texts import PLACE, PLAN, REPAIR, REVIEW_ALL, REVIEW_PART, STRUCTURE

LEFT_OUT = "R5"  # the item the model leaves out of the response


def structure_answer(user: str) -> Rec:
    """One part for each prescribed item (P label) shown, the scoring criteria on the first part."""
    prescribed = re.findall(r"^(P\d+) \| (.*?) \|", user, re.M)
    c_labels = re.findall(r"^(C\d+) \|", user.split("STATEMENTS ABOUT HOW")[1], re.M)
    parts = [{"key": f"S{n}", "title": title, "kind": "section", "proposed": False, "from": [lab], "limit": "",
              "criteria": c_labels if n == 1 else [], "cite": [], "note": ""} for n, (lab, title) in enumerate(prescribed, 1)]
    return {"source": "buyer", "why": "the buyer prescribes these parts", "parts": parts, "criteria_whole": [], "not_criteria": [],
            "attachments": [], "not_parts": [], "returned_as": [], "groups": []}


def place_answer(user: str, skip: tuple[str, ...] = ()) -> Rec:
    """Every item shown goes to the first part, except LEFT_OUT, which is left out; the labels in `skip` are not answered."""
    labels = re.findall(r"^([RG]\d+) \|", user.split("ITEMS (label")[1], re.M)
    rows = [{"label": lab, "places": [] if lab == LEFT_OUT else ["S1"], "status": "left out" if lab == LEFT_OUT else "",
             "reason": "it is not about the response" if lab == LEFT_OUT else ""} for lab in labels if lab not in skip]
    return {"placements": rows}


def plan_answer(user: str) -> Rec:
    labels = re.findall(r"^([RG]\d+) \|", user.split("ITEMS PLACED IN IT")[1].split("THE BUYER'S HEADINGS")[0], re.M)
    return {"what_it_is": "A part", "must_show": [], "items": [{"label": lab, "say": f"answer {lab}", "nothing_to_write": False} for lab in labels],
            "risks": [], "split": {"decision": "no split", "reason": "short", "at_part_level": [], "subsections": []}}


def bot(*, structure: Callable[[str, int], Rec | str] = lambda user, n: structure_answer(user),
        place: Callable[[str, int], Rec | str] = lambda user, n: place_answer(user),
        plan: Callable[[str, int], Rec | str] = lambda user, n: plan_answer(user),
        review_all: Rec = {"same": [], "file_of": []}, repair: Callable[[str, int], Rec | str] = lambda user, n: {"calls": []}) -> Scripted:
    """A model that answers every step well. `structure(user, n)` and `place(user, n)` and `plan(user, n)` (n counts the asks of all parts) give the answer to the n-th ask (from 1) and may be
    replaced to give a bad one."""
    seen = {"structure": 0, "place": 0, "plan": 0, "repair": 0}

    def reply(system: str, user: str) -> str:
        if system == REPAIR:
            seen["repair"] += 1
            out: Rec | str = repair(user, seen["repair"])
        elif system in (REVIEW_ALL, REVIEW_PART):
            out = review_all if system == REVIEW_ALL else {"findings": []}
        elif system == STRUCTURE:
            seen["structure"] += 1
            out = structure(user, seen["structure"])
        elif system == PLACE:
            seen["place"] += 1
            out = place(user, seen["place"])
        else:
            assert system == PLAN
            seen["plan"] += 1
            out = plan(user, seen["plan"])
        return out if isinstance(out, str) else json.dumps(out)

    return Scripted(completions=reply)


def bid(tmp_path: Path) -> tuple[Ledger, View]:
    return make_bid(tmp_path)


async def outline_of(model: Scripted, tmp_path: Path, *, about: str = "the whole response", progress: Callable[[str], None] | None = None) -> Rec:
    ledger, view = make_bid(tmp_path)
    return await make_outline(model, ledger, view, about=about, progress=progress)
