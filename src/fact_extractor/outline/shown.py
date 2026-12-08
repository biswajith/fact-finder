"""A stored outline as its readers show it: the counts and the answers (the chat's summary and the card), and the whole outline as the
outline page shows it (`page_record`). Pure code over a record of either version: what a version-1 record lacks reads as empty.

What only the bid can tell (whether the outline is out of date, whether a later outline replaced it) is the caller's to add.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from ..domain.records import Rec, as_list, recs, strs, text
from ..domain.types import Json
from ..matrix.model import WHOLE
from .answer import answerable, shown_question
from .building import plan_shown
from .edit import editable
from .instructions import shown_instructions
from .resume import closed_answers, open_questions
from .shaping import labels_of

SOURCES = ("document", "team", "internal")  # where a due date comes from


def answers_of(record: Rec, closed: Mapping[str, Rec]) -> list[Rec]:
    """The questions answered on the way to this outline, then those of it closed by an answer that changed nothing:
    {"question", "answer", "changed"}. An answer of an older record always made a new outline."""
    return [{"question": text(a, "question"), "answer": text(a, "answer"), "changed": a.get("changed") is not False}
            for a in recs(record, "answers") + closed_answers(record, closed)]


def counts_of(record: Rec) -> dict[str, int]:
    """How many requirements and pass/fail conditions the outline holds, and how many of them were left out, are for sending or
    were not placed. A twin (a requirement on exactly the facts of a pass/fail condition) counts once, as the condition; evaluation
    statements are not items (each part counts its own)."""
    once = [x for x in recs(record, "items") if text(x, "list") == "gate" or (text(x, "list") == "requirement" and not text(x, "same_as"))]
    where = [text(x, "where") for x in once]
    return {"items": len(once), "left_out": where.count("left_out"), "sending": where.count("sending"), "not_placed": where.count("not_placed")}


class _Items:
    """The record's items by label, each shown with what the plan of one part says of it and the open conflicts it is in."""

    def __init__(self, record: Rec, links: Sequence[Rec]) -> None:
        self.by_label = {text(x, "label"): x for x in recs(record, "items")}
        self.links = links

    def view(self, lab: str, said: Mapping[str, Rec] | None = None) -> Rec:
        x = self.by_label.get(lab, {"label": lab})
        row = (said or {}).get(lab, {})
        return {"label": lab, "list": text(x, "list"), "text": text(x, "text"), "same_as": text(x, "same_as"), "main": text(x, "main"),
                "places": as_list(strs(x, "places")), "status": text(x, "status"), "reason": text(x, "reason"), "say": text(row, "say"),
                "nothing_to_write": row.get("nothing_to_write") is True,
                "conflicts": [text(c, "conflict_id") for c in self.links if lab in strs(c, "labels")],
                "fact_ids": as_list(strs(x, "fact_ids"))}

    def where(self, bucket: str) -> list[Rec]:
        """The items that went to a bucket, in the order of the lists; an R twin is left out (its pass/fail twin stands for both)."""
        return [self.view(lab) for lab, x in self.by_label.items() if text(x, "where") == bucket and not self.twin(x)]

    def listed(self, bucket: str) -> list[Json]:
        return as_list(self.where(bucket))

    @staticmethod
    def twin(x: Rec) -> bool:
        return text(x, "list") == "requirement" and bool(text(x, "same_as"))


def _files(record: Rec, p: Rec) -> list[Rec]:
    """The files a part is returned as: {"name", "purpose", "parts", "why"}."""
    files = recs(record, "returned_as")
    purposes = strs(p, "returned_purpose")
    out: list[Rec] = []
    for n, name in enumerate(strs(p, "returned_as")):
        f = next((q for q in files if text(q, "name") == name), {})
        out.append({"name": name, "purpose": purposes[n] if n < len(purposes) else text(f, "purpose"),
                    "parts": as_list(labels_of(f.get("parts"))), "why": text(f, "why")})
    return out


def _part(record: Rec, p: Rec, *, its: _Items, words: Mapping[str, str]) -> Rec:
    plan = p.get("plan")
    said = {text(r, "label"): r for r in recs(plan, "items")} if isinstance(plan, dict) else {}
    return {"key": text(p, "key"), "title": text(p, "title"), "kind": text(p, "kind"), "proposed": p.get("proposed") is True,
            "limit": text(p, "limit"), "group": text(p, "group"), "purpose": text(p, "purpose"), "buyer_words": text(p, "buyer_words"),
            "returned_as": as_list(_files(record, p)), "tables": as_list(strs(p, "tables")),
            "items": as_list(its.view(x, said) for x in strs(p, "items")), "also": as_list(its.view(x, said) for x in strs(p, "also")),
            "criteria": as_list(its.view(x) for x in strs(p, "criteria")), "plan": plan_shown(plan),
            "plan_faults": as_list(strs(p, "plan_faults")), "guidance": [{"id": i, "words": words.get(i, "")} for i in strs(p, "guidance")]}


def _due(record: Rec) -> Rec | None:
    due = record.get("due")
    if not isinstance(due, dict):
        return None
    source = text(due, "source")
    return {"value": text(due, "value"), "source": source if source in SOURCES else "document", "doc": text(due, "doc"),
            "set_on": text(due, "set_on")}


def page_record(record: Rec, *, closed: Mapping[str, Rec], links: Sequence[Rec]) -> Rec:
    """The whole stored outline as the outline page shows it (the API's `OutlinePageOut` but `stale`): its parts with their items,
    plans and the customer's instructions for each, its groups, what applies to or scores the whole response, what is for sending,
    left out, needs no response, is not a scoring criterion or was not placed, the open questions, the answers, the open conflicts
    (`links`: `conflict_links` of the bid as it is now), the customer's instructions and the counts. `editable` and `answerable` are
    the record's own; the caller adds whether a later outline replaced it and whether the bid changed since."""
    its = _Items(record, links)
    words = {text(i, "id"): text(i, "words") for i in recs(record, "instructions")}
    groups: list[Json] = [{"key": text(g, "key"), "title": text(g, "title"), "parts": as_list(labels_of(g.get("parts"))),
                           "rules": as_list(its.view(lab) for lab, x in its.by_label.items() if text(g, "key") in strs(x, "places") and not its.twin(x))}
                          for g in recs(record, "groups")]
    counts: Rec = {k: n for k, n in counts_of(record).items()}
    whole = [its.view(lab) for lab, x in its.by_label.items() if WHOLE in strs(x, "places") and not its.twin(x)]
    return {"id": text(record, "id"), "about": text(record, "about"), "created": text(record, "created"),
            "version": record.get("version") if isinstance(record.get("version"), int) else 1, "editable": editable(record),
            "answerable": not answerable(record), "due": _due(record),
            "parts": as_list(_part(record, p, its=its, words=words) for p in recs(record, "parts")), "groups": groups,
            "whole": as_list(x for x in whole if x["list"] != "criterion"), "whole_criteria": as_list(x for x in whole if x["list"] == "criterion"),
            "sending": its.listed("sending"), "left_out": its.listed("left_out"), "no_response": its.listed("no_response"),
            "not_criteria": its.listed("not_criteria"), "not_placed": its.listed("not_placed"),
            "questions": as_list(shown_question(q) for q in open_questions(record, closed)), "answers": as_list(answers_of(record, closed)),
            "conflicts": as_list({"id": text(c, "conflict_id"), **{k: c.get(k) for k in ("title", "internal", "labels", "parts")}} for c in links),
            "instructions": as_list(shown_instructions(record)), "counts": counts}
