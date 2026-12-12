"""The customer's answer to one open question of a stored outline, given after the outline was made.

The outline is not made again. The draft is rebuilt from the record as the repair left it. An option carries the one change choosing
it makes: code applies it (`edits.apply`), with no repair call. An option with no change, or words the repair agent settles with
no change, leave the outline as it is: no new record is made (`Answered.record` is None) and the caller closes the question
(`stored.close_question`). Words that change the outline are settled by the repair agent with the same tools (`repair_turns`, one
extra block in its message). No part is planned (the outline is the proposal outline only); the record is built and written by the
same code as a new outline's (`run.record_of`). An answer that changes the outline is kept as one of the customer's instructions
(`instructions.instruction_of`), applied again when the outline is made again. Refusals are strict and precise (`OutlineError`):
nothing is stored when the answer cannot be applied. A record of version 1 (made before questions carried their changes) is read as
it is, but never answered. What answering and changing the outline in words share is in `resume.py`.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone

from ..domain.records import Rec, as_list, rec_of, recs, sub, text
from ..ledger import Ledger
from ..llm.completion import CompletionClient
from ..matrix import View
from .asking import Asker, Watch
from .building import opening, show_fix
from .draft import Draft
from .edits import apply
from .errors import OutlineError
from .findings import open_findings, refresh
from .gather import internal_guard
from .instructions import answer_words, instruction_of, leave_for_customer
from .resume import closed_answers, draft_of, fresh, open_questions, remade, resumed_run, words_turns
from .run import VERSION, record_of
from .state import Run
from .texts import P_ANSWER

MAX_WORDS = 500  # characters of the customer's own words
NOT_APPLIED = "the answer could not be applied: finding {finding} is {state} after the repair turns{last}"  # `resume.words_turns`

__all__ = ["Answer", "Answered", "answer_question", "answerable", "check_answer", "closed_answers", "open_questions", "shown_question"]


@dataclass(frozen=True)
class Answer:
    """What the customer sent for one question: the finding it is for, and exactly one of an option's key or their own words."""

    finding: str
    option: str | None = None
    words: str | None = None


@dataclass(frozen=True)
class Answered:
    """What an answer gave. `record`: the new outline (no `id`: the caller stores it), or None when the answer leaves the outline as
    it is (nothing new is stored; the caller closes the question with `stored.close_question(paths, id, answer)`). `answer`:
    {"finding", "question", "option": key or "", "answer": the option's text or the words, "state": "fixed"|"left", "did": [str],
    "changed": bool}."""

    record: Rec | None
    answer: Rec


def answerable(record: Rec) -> str:
    """"" when a question of this stored outline can be answered; else the reason in plain words."""
    rep = sub(record, "repair")
    if not sub(rep, "after") or not isinstance(rep.get("findings"), list) or not sub(record, "resume"):
        return f"outline {text(record, 'id')} was made before answers were supported"
    if record.get("version") not in (2, VERSION):
        return f"outline {text(record, 'id')} was made before questions carried their changes"
    return ""


def shown_question(q: Rec) -> Rec:
    """A stored question as its readers show it, from a record of either version: {"finding", "question", "found", "buyer_words":
    [the words], "why_open", "options": [{"key", "label", "changes": bool, "did"}]}. An option of a version-1 record has a label and no
    change; such a question has no found, buyer's words or why."""
    return {"finding": text(q, "finding"), "question": text(q, "question"), "found": text(q, "found"),
            "buyer_words": [text(w, "words") for w in recs(q, "buyer_words")], "why_open": text(q, "why_open"),
            "options": [{"key": text(o, "key"), "label": text(o, "text") or text(o, "label"), "changes": isinstance(o.get("change"), dict),
                         "did": text(o, "did")} for o in recs(q, "options")]}


def check_answer(record: Rec, *, finding: str, option: str | None, words: str | None, closed: Mapping[str, Rec] | None = None) -> Rec:
    """The open question this answer is for. OutlineError (what was wrong and what to send instead) when it cannot be one. `closed`:
    the questions of the record already answered with no change (`stored.closed_questions`)."""
    why = answerable(record)
    if why:
        raise OutlineError(f"{why}: make the outline again")
    q = _open_question(record, finding, closed or {})
    if (option is None) == (words is None):
        raise OutlineError("option and words: send exactly one of them, option (the key of one of the question's options) "
                           "or words (the customer's own words)")
    if option is not None:
        keys = recs(q, "options")
        if option not in [text(o, "key") for o in keys]:
            raise OutlineError(f"option: {option!r} is not an option of this question; send one of: "
                               + "; ".join(f"{text(o, 'key')} ({text(o, 'text')})" for o in keys))
    elif not 1 <= len((words or "").strip()) <= MAX_WORDS:
        raise OutlineError(f"words: it is {len((words or '').strip())} characters; send 1 to {MAX_WORDS} characters of the customer's own words")
    return q


def _open_question(record: Rec, finding: str, closed: Mapping[str, Rec]) -> Rec:
    """The open question of the finding; OutlineError when it was closed or there is none."""
    if finding in closed:
        raise OutlineError(f"finding {finding} was already answered ({text(closed[finding], 'answer')}); this outline has no open question for it")
    asked = open_questions(record, closed)
    q = next((x for x in asked if x.get("finding") == finding), None)
    if q is None:
        have = ", ".join(text(x, "finding") for x in asked)
        raise OutlineError(f"finding: {finding!r} has no open question in outline {text(record, 'id')}; "
                           + (f"send one of the findings that have an open question: {have}" if have else "this outline has no open question"))
    return q


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _given(d: Draft, q: Rec, words: str) -> None:
    """The answered finding is open again and carries the customer's words (`customer`: they stand in for the buyer's words), with
    the question as it was shown."""
    f = d.findings[text(q, "finding")]
    f["state"], f["customer"] = "open", True
    f.pop("reason", None)
    f["answer"] = {"question": text(q, "question"), "found": text(q, "found"), "options": as_list(copy.deepcopy(recs(q, "options"))),
                   "text": words}


def _apply_option(asker: Asker, d: Draft, q: Rec, *, option: Rec) -> str:
    """Apply the change the option carries, by code, as a call on the answered finding with the option's text as the reason; the
    finding is then fixed. The customer chose it, so the change is theirs: a finding it opens about what it changed is left
    (`leave_for_customer`). Returns what the change did. OutlineError when the change is
    refused on the draft as it is now."""
    fid, why = text(q, "finding"), text(option, "text")
    f = d.findings[fid]
    f["state"], f["customer"] = "open", True
    f.pop("reason", None)
    since = len(d.changes)
    kind, did = apply(d, {**rec_of(option.get("change")), "finding": fid, "reason": why}, turn=0)
    if kind != "applied":
        raise OutlineError(f"the change of option {text(option, 'key')} could not be applied: {did}; make the outline again")
    was = [text(x, "id") for x in open_findings(d)]
    refresh(d)
    leave_for_customer(d, was, since=since)
    f["state"], f["reason"] = "fixed", why
    show_fix(asker, d, did)
    return did


async def answer_question(client: CompletionClient, ledger: Ledger, view: View, *, record: Rec, answer: Answer,
                          watch: Watch = Watch(), closed: Mapping[str, Rec] | None = None) -> Answered:
    """The outline after the customer's answer to one open question (`Answered`). `closed`: the record's questions already answered
    with no change (`stored.closed_questions`).

    OutlineError when the answer cannot be one (`check_answer`), when the bid changed since the outline was made, when an internal
    fact reaches a prompt, or when the answer could not be applied. Nothing is stored here."""
    shut = dict(closed or {})
    q = check_answer(record, finding=answer.finding, option=answer.option, words=answer.words, closed=shut)
    g = fresh(ledger, view, record, then=", then answer")
    option = next((o for o in recs(q, "options") if text(o, "key") == answer.option), None)
    said: Rec = {"finding": answer.finding, "question": text(q, "question"), "option": answer.option or "",
                 "answer": text(option, "text") if option else (answer.words or "").strip()}
    if option is not None and option.get("change") is None:
        return Answered(None, {**said, "state": "left", "did": [], "changed": False})
    texts, names = internal_guard(ledger, g)
    run = resumed_run(record, g, Asker(client, texts, names, watch.progress, watch.build), closed=shut)
    d = draft_of(record, g, skip=q, closed=shut)
    opening(run.asker, d)
    since = len(d.changes)
    state, turns = await _settled(run, d, q, option=option, said=said)
    did = [text(c, "did") for c in d.changes[since:]]
    if option is None and all(c.get("tool") == "no_change" for c in d.changes[since:]):
        return Answered(None, {**said, "state": state, "did": as_list(did), "changed": False})
    run.answers.append({**said, "state": state, "did": as_list(did), "changed": True})
    _kept(d, q, said=said, since=since)
    await remade(run, d, record, turns=turns)
    return Answered(record_of(run, client, view), run.answers[-1])


async def _settled(run: Run, d: Draft, q: Rec, *, option: Rec | None, said: Rec) -> tuple[str, int]:
    """The answer applied: an option's change by code, or the customer's words by the repair agent. (how the finding ended, the
    repair turns used)."""
    if option is not None:
        run.asker.say("Applying your answer")
        _apply_option(run.asker, d, q, option=option)
        return "fixed", 0
    _given(d, q, text(said, "answer"))
    return await words_turns(run, d, text(q, "finding"), step="7-answer", purpose=P_ANSWER, saying="Applying your answer", what=NOT_APPLIED)


def _kept(d: Draft, q: Rec, *, said: Rec, since: int) -> None:
    """The answer that changed the outline is kept as one of the customer's instructions: its words are the question and the answer
    (the option's text or theirs)."""
    d.instructions.append(instruction_of(d, text(q, "finding"), since=since, words=answer_words(text(q, "question"), text(said, "answer")),
                                         source="answer", at=now()))


