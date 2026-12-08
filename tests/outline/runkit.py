"""Shared by the tests of the whole outline run: a model that answers the steps from what it is shown, on the made-up bid of outlinekit."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path

from outlinekit import make_bid, make_rich_bid

from fact_extractor.domain.records import Rec
from fact_extractor.ledger import Ledger
from fact_extractor.llm.scripted import Scripted
from fact_extractor.matrix import View
from fact_extractor.outline import Watch
from fact_extractor.outline.run import make_outline
from fact_extractor.outline.texts import PLACE, PLAN, REPAIR, REVIEW_ALL, REVIEW_PART, STRUCTURE

LEFT_OUT = "R5"  # the item the model leaves out of the response


def structure_answer(user: str) -> Rec:
    """One section for each prescribed item (P label) shown."""
    prescribed = re.findall(r"^(P\d+) \| (.*?) \|", user, re.M)
    parts = [{"key": f"S{n}", "title": title, "kind": "section", "proposed": False, "from": [lab], "limit": "", "cite": [], "note": "",
              "purpose": ""} for n, (lab, title) in enumerate(prescribed, 1)]
    return {"source": "buyer", "why": "the buyer prescribes these parts", "parts": parts, "attachments": [], "not_parts": [], "returned_as": [],
            "groups": []}


def place_row(lab: str) -> Rec:
    """An item answered in full at the first part; an evaluation statement scoring it; LEFT_OUT left out."""
    if lab == LEFT_OUT:
        return {"label": lab, "places": [], "main": "", "status": "left out", "reason": "it is not about the response"}
    return {"label": lab, "places": ["S1"], "main": "" if lab.startswith("C") else "S1", "status": "", "reason": ""}


def place_answer(user: str, skip: tuple[str, ...] = ()) -> Rec:
    """Every item shown goes to the first part, except LEFT_OUT, which is left out; the labels in `skip` are not answered."""
    labels = re.findall(r"^([RGC]\d+) \|", user.split("ITEMS (label")[1], re.M)
    return {"placements": [place_row(lab) for lab in labels if lab not in skip]}


def plan_answer(user: str) -> Rec:
    """Every item answered here in full or mentioned here gets an entry."""
    shown = user.split("ITEMS ANSWERED HERE IN FULL")[1].split("THE BUYER'S HEADINGS")[0]
    labels = re.findall(r"^([RG]\d+) \|", shown, re.M)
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


async def outline_of(model: Scripted, tmp_path: Path, *, about: str = "the whole response", progress: Callable[[str], None] | None = None,
                     build: Callable[[Rec], None] | None = None) -> Rec:
    ledger, view = make_bid(tmp_path)
    return await make_outline(model, ledger, view, about=about, watch=Watch(progress, build))


# ---- the richer bid: a form with what it is for and the rows of its table, an item also mentioned elsewhere, a statement that
# scores the whole response, and a question with the change each option makes
FORM_PURPOSE = "Prices every line item of the service; the prices asked for are answered in it rather than in the written parts"
ASK = "Should the management part be answered in the price form?"
SAME = {"same": [{"parts": ["S2", "S3"], "why": "both describe the monthly service", "certain": True}], "file_of": []}


def rich_structure(user: str) -> Rec:
    """The sections of `structure_answer`, the third a form sent back as the table T1."""
    ans = structure_answer(user)
    ans["parts"][2].update(kind="form", purpose=FORM_PURPOSE)
    ans["attachments"] = [{"ref": "T1", "what": "the price table of Form P", "decision": "send back", "as": "form", "part": "S3",
                           "reason": "the buyer asks for it completed"}]
    return ans


def rich_row(lab: str) -> Rec:
    """R1 answered in full in S1 and mentioned in S2; C2 scores the whole response; the rest as `place_row`."""
    if lab == "R1":
        return {"label": lab, "places": ["S1", "S2"], "main": "S1", "status": "", "reason": ""}
    if lab == "C2":
        return {"label": lab, "places": ["whole"], "main": "", "status": "", "reason": ""}
    return place_row(lab)


def rich_place(user: str, n: int = 0) -> Rec:
    labels = re.findall(r"^([RGC]\d+) \|", user.split("ITEMS (label")[1], re.M)
    return {"placements": [rich_row(lab) for lab in labels]}


MERGE_INTO_FORM = {"tool": "merge_parts", "keep": "S3", "drop": "S2"}


def asking(options: list[Rec]) -> Callable[[str, int], Rec]:
    """A repair agent that asks the customer about the first open finding, with these options."""
    def repair(user: str, n: int) -> Rec:
        finding = re.search(r"^OPEN FINDINGS.*\n(\S+) \|", user, re.M).group(1)  # type: ignore[union-attr]
        return {"calls": [{"tool": "ask_customer", "finding": finding, "reason": "the documents read both ways", "question": ASK,
                           "found": "The management part and the price form both describe the monthly service.",
                           "buyer_words": ["Explain how the service is run, staffed and reported on each month.",
                                           "Complete Form P with a price for every line item of the service."],
                           "why_open": "Neither line says whether the management answer belongs in the form or apart from it.",
                           "options": options}]}
    return repair


OPTIONS = [{"text": "Answer the management part inside the price form", "change": MERGE_INTO_FORM},
           {"text": "Keep the management part as its own section", "change": None}]


def rich_bot(*, review_all: Rec = SAME, **kw: Callable[[str, int], Rec | str]) -> Scripted:
    """A model for the richer bid: the review finds the parts that are one (`review_all`), and the agent asks one question with OPTIONS."""
    return bot(structure=kw.get("structure", lambda user, n: rich_structure(user)), place=kw.get("place", rich_place),
               review_all=review_all, repair=kw.get("repair", asking(OPTIONS)), plan=kw.get("plan", lambda user, n: plan_answer(user)))


async def rich_outline(model: Scripted, tmp_path: Path) -> tuple[Ledger, View, Rec]:
    """The richer bid's ledger and view and its outline, as stored (with an id)."""
    ledger, view = make_rich_bid(tmp_path)
    return ledger, view, {"id": "o_0123456789", **await make_outline(model, ledger, view, about="the whole response")}


# ---- the customer's instructions: an outline with no finding, an agent that carries out their words, and the same bid made again
# with the parts in another order under other keys
NO_FINDINGS = {"same": [], "file_of": []}
TURNED = {"S1": "S2", "S2": "S3", "S3": "S1"}  # the key each part of the first outline has in the outline made again


def instruction_id(user: str) -> str:
    """The id of the open finding of check I in a repair message."""
    found = re.search(r"^(I\d+) \| I \|", user, re.M)
    assert found is not None, "no open instruction in the message"
    return found.group(1)


def carrying_out(turns: list[list[Rec]]) -> Callable[[str, int], Rec]:
    """A repair agent that answers turn n with the calls turns[n-1] on the open instruction (no call once the list is used up)."""
    def repair(user: str, n: int) -> Rec:
        calls = turns[n - 1] if n <= len(turns) else []
        return {"calls": [{"finding": instruction_id(user), "reason": "the customer said so", **c} for c in calls]}
    return repair


def turned_structure(user: str) -> Rec:
    """The sections of `rich_structure` with the form first: S1 the price form, S2 the technical part, S3 the management part."""
    ans = rich_structure(user)
    tech, mgmt, form = ans["parts"]
    ans["parts"] = [{**form, "key": "S1"}, {**tech, "key": "S2"}, {**mgmt, "key": "S3"}]
    ans["attachments"][0]["part"] = "S1"
    return ans


def turned_place(user: str, n: int = 0) -> Rec:
    """`rich_place` with every part under its key in `turned_structure`."""
    ans = rich_place(user)
    for row in ans["placements"]:
        row["places"] = [TURNED.get(p, p) for p in row["places"]]
        row["main"] = TURNED.get(row["main"], row["main"])
    return ans


def plain_bot(**kw: Callable[[str, int], Rec | str]) -> Scripted:
    """A model for the richer bid whose review finds nothing: the outline has no question."""
    return rich_bot(review_all=NO_FINDINGS, **kw)


async def plain_outline(tmp_path: Path) -> tuple[Ledger, View, Rec]:
    """The richer bid's outline with no finding and no question (S1 3 Technical, S2 4 Management, S3 Form P Price form), as stored."""
    return await rich_outline(plain_bot(), tmp_path)


def made_again(**kw: Callable[[str, int], Rec | str]) -> Scripted:
    """A model that makes the richer bid's outline again with the parts turned (`turned_structure`)."""
    return plain_bot(structure=lambda user, n: turned_structure(user), place=turned_place, **kw)
