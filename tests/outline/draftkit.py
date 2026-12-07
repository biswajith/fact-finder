"""Shared by the check-and-repair tests: a small draft of an outline, calls to the tools, and a scripted model for the loop."""

from __future__ import annotations

import json
from collections.abc import Callable

from fact_extractor.domain.records import Rec
from fact_extractor.llm.scripted import Scripted
from fact_extractor.outline.asking import Asker
from fact_extractor.outline.draft import Draft
from fact_extractor.outline.edits import apply
from fact_extractor.outline.findings import refresh
from fact_extractor.outline.texts import REPAIR, REVIEW_ALL, REVIEW_PART

PRICE_SHEET = "Price sheet.xlsx"
UNIT_TEXT = "Pricing is set out in Section 4 and the price “sheet” – Tab 2 – must be completed."


def part(key: str, title: str, kind: str, proposed: bool, frm: list[str], words: str = "") -> Rec:
    return {"key": key, "title": title, "kind": kind, "proposed": proposed, "from": frm, "limit": "", "criteria": [], "cite": [], "note": "",
            "buyer_words": words}


def draft(**over: object) -> Draft:
    """Four parts (S2 is proposed and in the middle, S3 is returned as a price sheet and points to Section 4), six items at S1 (R6 at S4
    too; R5 and R6 come from Section 4.2), one buyer document of three lines."""
    parts = [part("S1", "Technical response", "section", False, ["P1"], "Answer the scope"), part("S2", "Extras", "section", True, []),
             part("S3", "Pricing", "section", False, ["P2"], "see Section 4 for the scope of work"),
             part("S4", "Certification form", "form", False, ["P3"], "complete the form")]
    placements = {f"R{i}": {"places": ["S1"], "status": "", "reason": ""} for i in range(1, 7)}
    placements["R6"]["places"] = ["S1", "S4"]
    info = {f"R{i}": {"heading": "4.2 Scope" if i in (5, 6) else "1 Intro", "text": f"item {i}", "kind": "requirement"} for i in range(1, 7)}
    args: dict[str, object] = {
        "parts": parts, "groups": [], "returned_as": [{"label": "P4", "name": PRICE_SHEET, "parts": ["S3"], "why": "price goes in the sheet"}],
        "not_parts": [], "placements": placements, "attachments": [], "criteria_whole": [], "items_info": info,
        "headings": [{"ref": "H1", "doc_no": 1, "title": "Intro", "page": 1, "units": 1}],
        "units_by_doc": {1: [{"id": "u1", "text": "hello", "section": "Intro"}, {"id": "u2", "text": UNIT_TEXT, "section": "Intro"},
                             {"id": "u3", "text": "Sec.: Tab 1 | Title: Cover Letter | Required content: confirms R1", "kind": "table_row",
                              "section": "Intro"}]}}
    args.update(over)
    return Draft(**args)  # type: ignore[arg-type]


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
