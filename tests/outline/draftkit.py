"""Shared by the check-and-repair tests: a small draft of an outline, calls to the tools, and a scripted model for the loop."""

from __future__ import annotations

import json
from collections.abc import Callable

from fact_extractor.domain.records import Rec
from fact_extractor.llm.scripted import Scripted
from fact_extractor.outline.asking import Asker
from fact_extractor.outline.draft import Draft
from fact_extractor.outline.edits import apply, set_guidance
from fact_extractor.outline.findings import refresh
from fact_extractor.outline.instructions import WHAT_EDIT, instruction_finding, instruction_of, next_id
from fact_extractor.outline.texts import REPAIR, REVIEW_ALL, REVIEW_PART

PRICE_SHEET = "Price sheet.xlsx"
GOOD = "Pricing is set out in Section 4"  # words of the buyer's document below
UNIT_TEXT = "Pricing is set out in Section 4 and the price “sheet” – Tab 2 – must be completed."


def part(key: str, title: str, kind: str, proposed: bool, frm: list[str], words: str = "") -> Rec:
    return {"key": key, "title": title, "kind": kind, "proposed": proposed, "from": frm, "limit": "", "cite": [], "note": "",
            "buyer_words": words}


def placed(*places: str, main: str | None = None) -> Rec:
    """A placement at these places; the main place is the first unless given ("" for an evaluation statement)."""
    return {"places": list(places), "main": places[0] if main is None and places else (main or ""), "status": "", "reason": ""}


def with_criterion(**over: object) -> Draft:
    """The draft with one evaluation statement C1 placed at S1 and S3."""
    return refreshed(placements={**draft().placements, "C1": placed("S1", "S3", main="")},
                     items_info={**draft().items_info, "C1": {"heading": "", "text": "how well it is explained", "kind": "criterion"}}, **over)


def draft(**over: object) -> Draft:
    """Four parts (S2 is proposed and in the middle, S3 is returned as a price sheet and points to Section 4), six items whose main place
    is S1 (R6 is also mentioned at S4; R5 and R6 come from Section 4.2), one buyer document of three lines."""
    parts = [part("S1", "Technical response", "section", False, ["P1"], "Answer the scope"), part("S2", "Extras", "section", True, []),
             part("S3", "Pricing", "section", False, ["P2"], "see Section 4 for the scope of work"),
             part("S4", "Certification form", "form", False, ["P3"], "complete the form")]
    placements = {f"R{i}": placed("S1") for i in range(1, 7)}
    placements["R6"] = placed("S1", "S4")
    info = {f"R{i}": {"heading": "4.2 Scope" if i in (5, 6) else "1 Intro", "text": f"item {i}", "kind": "requirement"} for i in range(1, 7)}
    args: dict[str, object] = {
        "parts": parts, "groups": [], "returned_as": [{"label": "P4", "name": PRICE_SHEET, "parts": ["S3"], "why": "price goes in the sheet"}],
        "not_parts": [], "placements": placements, "attachments": [], "items_info": info,
        "headings": [{"ref": "H1", "doc_no": 1, "title": "Intro", "page": 1, "units": 1}],
        "units_by_doc": {1: [{"id": "u1", "text": "hello", "section": "Intro"}, {"id": "u2", "text": UNIT_TEXT, "section": "Intro"},
                             {"id": "u3", "text": "Sec.: Tab 1 | Title: Cover Letter | Required content: confirms R1", "kind": "table_row",
                              "section": "Intro"}]}}
    args.update(over)
    return Draft(**args)  # type: ignore[arg-type]


FORM_WORDS = "7. Social value form: completed Annex B / 3. Return the signed declaration"  # joined by code from three lines
JOINED = "7. Social value form: completed Annex B"  # in the part's words as shown, in no one line
HEADING = "4.2 Scope of the services and the price schedule"
MARKED_LINE = "“All prices are firm for the contract term”"  # a line that is itself in quotation marks


def with_form(**over: object) -> Draft:
    """The draft and a buyer's form S5 whose buyer's words code joined as the outline joins them: a prescribed item's line with the
    line under it, then " / " and another item's line. The document gains those lines, a line in quotation marks, and a heading."""
    d = draft()
    units = [*d.units_by_doc[1], {"id": "u4", "text": "7. Social value form:", "section": "Intro"},
             {"id": "u5", "text": "completed Annex B", "section": "Intro"},
             {"id": "u6", "text": "3. Return the signed declaration", "section": "Intro"},
             {"id": "u7", "text": MARKED_LINE, "section": "Intro"}]
    return refreshed(parts=[*d.parts, part("S5", "7. Social value form", "form", False, ["P5", "P6"], FORM_WORDS)],
                     headings=[*d.headings, {"ref": "H2", "doc_no": 1, "title": HEADING, "page": 2, "units": 0}],
                     units_by_doc={1: units}, **over)


def ask_k3(finding: str, words: list[str], **over: object) -> Rec:
    """A question on finding K3 (S3 points to Section 4; R5 and R6 come from it) quoting `words`: mention R5 and R6 at S3, or leave."""
    return call("ask_customer", finding, **{
        "question": "Where are the Section 4 items answered?", "found": "The pricing part points to Section 4, whose items sit elsewhere.",
        "buyer_words": words, "why_open": "The pricing words name Section 4 but the items come from elsewhere.",
        "options": [{"text": "Mention them in the pricing part too", "change": {"tool": "add_place", "labels": ["R5", "R6"], "to": "S3"}},
                    {"text": "Keep the outline as it is", "change": None}], **over})


def refreshed(**over: object) -> Draft:
    d = draft(**over)
    refresh(d)
    return d


def ids(d: Draft) -> dict[str, str]:
    """The id of the finding of each check (the last one when a check has several)."""
    return {str(f["check"]): str(f["id"]) for f in d.findings.values()}


def call(tool: str, finding: str, **fields: object) -> Rec:
    return {"tool": tool, "finding": finding, "reason": "because", **fields}  # type: ignore[dict-item]


def refused(d: Draft, c: object, turn: int = 1) -> str:
    kind, msg = apply(d, c, turn)  # type: ignore[arg-type]
    assert kind == "refused", (kind, msg)
    return msg


def applied(d: Draft, c: object, turn: int = 1) -> str:
    kind, msg = apply(d, c, turn)  # type: ignore[arg-type]
    assert kind == "applied", (kind, msg)
    return msg


def asker(replies: Callable[[str, str], str]) -> tuple[Asker, Scripted]:
    """An Asker over a scripted model; `replies(system, user)` is the raw answer."""
    model = Scripted(completions=replies)
    return Asker(model), model


def by_prompt(v1: object = None, parts: dict[str, object] | None = None, repair: list[object] | None = None) -> Callable[[str, str], str]:
    """Replies by the kind of call: the all-parts review, the review of a part (by its key), and the repair turns in order."""
    turns = list(repair or [])

    def reply(system: str, user: str) -> str:
        if system == REVIEW_ALL:
            return json.dumps(v1 if v1 is not None else {"same": [], "file_of": []})
        if system == REVIEW_PART:
            key = user.split("\n")[1].split(" | ")[0]
            return json.dumps((parts or {}).get(key, {"findings": []}))
        assert system == REPAIR
        out = turns.pop(0) if turns else {"calls": []}
        return out if isinstance(out, str) else json.dumps(out)

    return reply


AT = "2026-12-07T10:00:00"


def shifted(instructions: list[Rec], **over: object) -> Draft:
    """The same bid made again: the same parts in another order with other keys (S1 Technical response, S2 Pricing, S3 Certification
    form, S4 Extras), the items as the placing step put them, and the instructions carried in. Not refreshed."""
    d = draft()
    tech, extras, pricing, form = (dict(p) for p in d.parts)
    parts = [{**tech, "key": "S1"}, {**pricing, "key": "S2"}, {**form, "key": "S3"}, {**extras, "key": "S4"}]
    placements = {f"R{i}": placed("S1") for i in range(1, 7)}
    placements["R6"] = placed("S1", "S3")
    args: dict[str, object] = {"parts": parts, "placements": placements,
                               "returned_as": [{"label": "P4", "name": PRICE_SHEET, "parts": ["S2"], "why": "price goes in the sheet"}],
                               "instructions": instructions, **over}
    return draft(**args)


def guided(d: Draft, finding: str, part: str, turn: int = 1) -> str:
    """The kept `set_guidance` applied by hand, with the change entry the repair loop made for it when it was a tool."""
    did = set_guidance(d, {"tool": "set_guidance", "finding": finding, "reason": "the customer said so", "part": part})
    d.changes.append({"turn": turn, "tool": "set_guidance", "finding": finding, "reason": "the customer said so", "did": did, "guidance": part})
    return did


def instructed(d: Draft, words: str, calls: list[Rec], *, turn: int = 1) -> Rec:
    """The customer's instruction carried out as an edit does it: finding I<n> opened, the calls applied on it, then done; the
    instruction is kept with the draft. Returns it."""
    iid = next_id(d.instructions)
    d.findings[iid] = instruction_finding(iid, words, d, what=WHAT_EDIT)
    since = len(d.changes)
    for c in calls:
        if c["tool"] == "set_guidance":  # no longer a repair tool: the kept guidance code, called as an outline stored before it was dropped did
            guided(d, iid, c["part"], turn)
        else:
            applied(d, {"finding": iid, "reason": "the customer said so", **c}, turn)
    applied(d, call("done", iid, reason="as they said"), turn)
    d.instructions.append(instruction_of(d, iid, since=since, words=words, source="words", at=AT))
    return d.instructions[-1]
