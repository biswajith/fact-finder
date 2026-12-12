"""The customer's instructions: their words, kept with the outline and handed back to the repair agent when the outline is made
again. Pure code.

An instruction: {"id" (I1, I2, ...), "source" ("words"|"answer"), "words" (the customer's exact words; for an answer that changed the
outline, the question and their answer, composed by code), "at", "state" ("applied"|"not applied"|"withdrawn"), "reason" (why it
is not applied), "did" (the change lines of the last time it changed the outline), "guidance" (what set_guidance named for it: a
part key, a group key or "whole"; only an instruction stored before the outline stopped planning has any), "guided" (those, by title,
the last time it guided a plan: keys change when the outline is made again), "withdrawn_at"}.

Nothing more is kept. When the outline is made again, every instruction not withdrawn is an open finding of check I again, with
the customer's words and what it did last time, and the repair agent applies it again with the tools or says with no_change why
not (`repair.apply_again`). An instruction that was only guidance for a plan is not handed back: it is "not applied", the reason
being that it belongs to the content outline, and it stays (`writing_only`).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

from ..domain.records import Rec, as_list, recs, strs, sub, text
from ..domain.types import Json
from ..matrix.model import WHOLE
from .draft import ACTS_ON, EDIT_TOOLS, Draft
from .gather import one_line

WHAT_EDIT = "an instruction of the customer (their words are under THE CUSTOMER'S WORDS)"
WHAT_AGAIN = ("an instruction the customer gave on an earlier outline, to apply again to this one (their words, and what it did "
              "then, are under THE CUSTOMER'S WORDS); when this outline already does what it asks, call done")
CONTENT_OUTLINE = "this belongs to the content outline"  # why an instruction about how to write a section is not applied
NOT_PLACES = ("start", "end")  # values of a call's fields that name no part, group or item


def standing(instructions: Iterable[Rec]) -> list[Rec]:
    """The instructions not withdrawn, in the order given: those applied again when the outline is made again."""
    return [i for i in instructions if text(i, "state") != "withdrawn"]


def next_id(instructions: list[Rec]) -> str:
    return f"I{len(instructions) + 1}"


def withdraw(instr: Rec, at: str) -> None:
    """The instruction no longer applies: it is not applied again and its guidance stops. What it changed stays."""
    instr["state"], instr["withdrawn_at"] = "withdrawn", at


def answer_words(question: str, answer: str) -> str:
    """The words of an instruction kept from an answer: the question and the answer the customer gave."""
    return f'asked "{one_line(question)}", they answered: {answer}'


# ---- a finding of the customer's words
def finding_words(f: Rec) -> str:
    """The customer's words a finding carries: an instruction's words, or their answer in words."""
    return text(f, "words") or text(sub(f, "answer"), "text")


def named_refs(words: str, draft: Draft) -> tuple[list[str], list[str]]:
    """The part keys and item labels the words name that the outline has (an R twin as its G label)."""
    parts = [k for k in dict.fromkeys(re.findall(r"\bS\d+\b", words)) if draft.part(k)]
    labels: list[str] = []
    for lab in re.findall(r"\b[RGC]\d+\b", words):
        twin = text(draft.items_info.get(lab, {}), "twin")
        held = twin if twin and lab not in draft.placements and twin in draft.placements else lab
        if held in draft.placements and held not in labels:
            labels.append(held)
    return parts, labels


def instruction_finding(iid: str, words: str, draft: Draft, *, what: str) -> Rec:
    """The open finding of check I that carries the customer's instruction to the repair agent."""
    parts, labels = named_refs(words, draft)
    return {"id": iid, "check": "I", "parts": as_list(parts), "labels": as_list(labels), "evidence": "", "what": what, "state": "open",
            "customer": True, "words": words}


def named(call: Rec, keys_before: list[str], draft: Draft) -> list[Json]:
    """What a customer's change is about: every part, group and item its call names, and the parts it made."""
    out = [x for f in ACTS_ON for x in [text(call, f), *strs(call, f)] if x and x not in NOT_PLACES]
    return as_list(dict.fromkeys([*out, *(k for k in draft.keys() if k not in keys_before)]))


# ---- what a finding's changes make of an instruction
def changes_of(draft: Draft, fid: str, since: int) -> list[Rec]:
    """The changes made for the finding since index `since` of the draft's changes."""
    return [c for c in draft.changes[since:] if c.get("finding") == fid]


def did_of(changes: Iterable[Rec]) -> list[str]:
    """What the changes that changed the outline did (done and no_change, and the kept set_guidance, change nothing in it)."""
    return [text(c, "did") for c in changes if c.get("tool") in EDIT_TOOLS]


def guidance_of(changes: Iterable[Rec]) -> list[str]:
    # Kept for the content-outline tool; the proposal outline does not call it (docs/outline-proposal-only-spec.md).
    return [text(c, "guidance") for c in changes if text(c, "guidance")]


def writing_only(instr: Rec) -> bool:
    """Whether the instruction was only about how to write a section: it was stored as guidance for a plan and changed nothing in the
    outline. The proposal outline has no plan to guide, so it is not applied again (`leave_for_content_outline`)."""
    return bool(guided_before(instr)) and not strs(instr, "did")


def leave_for_content_outline(instr: Rec) -> None:
    """The instruction stays, its words and its old guidance kept, and is not applied: it belongs to the writer's content outline."""
    instr.update(state="not applied", reason=CONTENT_OUTLINE, guided=as_list(guided_before(instr)), guidance=[])


def guided_name(draft: Draft, p: str) -> str:
    """A part by its key and title, a group as "group V1 Title", or the whole response."""
    return draft.place_text(p) if p == WHOLE or p in draft.group_keys() else draft.name(p)


def guided_before(instr: Rec) -> list[str]:
    """What the instruction guided the last time it guided a plan, by title (a record made before titles were kept: its keys)."""
    return strs(instr, "guided") or strs(instr, "guidance")


def instruction_of(draft: Draft, fid: str, *, since: int, words: str, source: str, at: str) -> Rec:
    """The instruction the finding's changes since `since` make: for words, the finding is the instruction (I<n>); for an answer, the
    answered finding, and the instruction takes the next id."""
    mine = changes_of(draft, fid, since)
    iid = fid if source == "words" else next_id(draft.instructions)
    guidance = guidance_of(mine)
    return {"id": iid, "source": source, "words": words, "at": at, "state": "applied", "reason": "", "did": as_list(did_of(mine)),
            "guidance": as_list(guidance), "guided": as_list(guided_name(draft, g) for g in guidance), "withdrawn_at": ""}


def settle_again(draft: Draft, instr: Rec, *, since: int) -> None:
    """An instruction handed back to the agent on an outline made again gets its state from how its finding ended: applied (its
    did and guidance now those of this outline; did and guided kept when nothing needed changing), else not applied with the reason.
    `done` is refused for one that guided a plan last time and guides none now (`edits.done`), so it is never applied guiding nothing."""
    f = draft.findings[text(instr, "id")]
    mine = changes_of(draft, text(f, "id"), since)
    state = text(f, "state")
    if state == "fixed":
        guidance = guidance_of(mine)
        instr.update(state="applied", reason="", did=as_list(did_of(mine) or strs(instr, "did")), guidance=as_list(guidance),
                     guided=as_list([guided_name(draft, g) for g in guidance] or guided_before(instr)))
        return
    instr.update(state="not applied", guidance=[])
    if state == "left":
        instr["reason"] = text(f, "reason")
    elif state == "asked":
        q = next((q for q in draft.questions if q.get("finding") == f["id"]), {})
        instr["reason"] = f"the outline asks you about it: {text(q, 'question')}"
    else:
        last = [text(r, "message") for r in draft.refusals if sub(r, "call").get("finding") == f["id"]]
        instr["reason"] = f"it could not be applied again: {last[-1] if last else 'no call settled it'}"


# ---- reading them
def guidance_by_part(draft: Draft) -> dict[str, list[Rec]]:
    # Kept for the content-outline tool; the proposal outline does not call it (docs/outline-proposal-only-spec.md).
    """part key -> the instructions not withdrawn whose guidance names it, its group or the whole response, in the order given (one
    not applied on an outline made again guides nothing; one not applied after a change in words that set guidance and then ended
    with no_change keeps the guidance it set). A part merged or removed into another since passes its guidance on to that one."""
    keys = draft.keys()
    out: dict[str, list[Rec]] = {}
    for instr in draft.instructions:
        if text(instr, "state") == "withdrawn":
            continue
        for target in strs(instr, "guidance"):
            for k in guided_parts(draft, followed(target, draft.gone, keys)):
                if instr not in out.setdefault(k, []):
                    out[k].append(instr)
    return out


def followed(k: str, gone: Mapping[str, str], keys: list[str]) -> str:
    """A part key followed through the parts merged or removed into another, to the part it is now."""
    seen: set[str] = set()
    while k not in keys and k in gone and k not in seen:
        seen.add(k)
        k = gone[k]
    return k


def guided_parts(draft: Draft, target: str) -> list[str]:
    # Kept for the content-outline tool; the proposal outline does not call it (docs/outline-proposal-only-spec.md).
    """The parts a guidance target stands for: every part for the whole response, a group's parts, or the part."""
    if target == WHOLE:
        return draft.keys()
    g = next((g for g in draft.groups if g.get("key") == target), None)
    if g is not None:
        return strs(g, "parts")
    return [target] if draft.part(target) else []


def shown_instructions(record: Rec) -> list[Rec]:
    """The record's instructions as their readers show them: {"id", "words", "source", "at", "state", "reason", "withdrawn_at", "did",
    "guidance"}. `guidance` is always empty: the outline plans no part, so the guidance an older record's parts hold is ignored."""
    return [{**{k: text(i, k) for k in ("id", "words", "source", "at", "state", "reason", "withdrawn_at")}, "did": as_list(strs(i, "did")),
             "guidance": []} for i in recs(record, "instructions")]


# ---- after a customer change
def leave_for_customer(draft: Draft, was_open: Iterable[str], *, since: int) -> None:
    """A finding the customer's changes since index `since` of the draft's changes opened is left: every finding but an
    instruction's that is open now and was not before, whose parts or items meet what one of those changes is about."""
    mine = [c for c in draft.changes[since:] if "named" in c]
    before = set(was_open)
    for f in [f for f in draft.findings.values() if f["state"] == "open" and f.get("check") != "I" and f["id"] not in before]:
        hit = next((c for c in mine if set(strs(c, "named")) & set(strs(f, "parts") + strs(f, "labels"))), None)
        if hit is not None:
            who = text(hit, "finding")
            words = one_line(finding_words(draft.findings.get(who, {})))[:80]
            f["state"], f["reason"] = "left", f'the customer\'s instruction {who} asks for this: "{words}"'
