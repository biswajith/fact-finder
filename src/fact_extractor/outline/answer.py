"""Step 9.5 of the outline: the customer's answer to one open question of a stored outline.

The outline is not made again. The draft is rebuilt from the record as the repair left it, the answered finding is opened again with
the answer, and the repair agent settles it with the same tools (`repair_turns`, one extra block in its message). Only the parts that
changed are planned again; the record is built and written by the same code as a new outline's (`run.record_of`).
Refusals are strict and precise (`OutlineError`): nothing is stored when the answer cannot be applied.
"""

from __future__ import annotations

import copy
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from ..domain.records import Rec, as_list, items, number, rec_of, recs, strs, sub, text
from ..ledger import Ledger
from ..llm.completion import CompletionClient
from ..matrix import View
from .asking import Asker
from .draft import Draft
from .errors import OutlineError
from .gather import Gathered, fingerprint, gather, internal_guard
from .repair import report, repair_turns
from .run import add_totals, items_info, part_record, plan_parts, record_of, sort_items, take_draft
from .state import Run
from .texts import P_ANSWER

MAX_WORDS = 500  # characters of the customer's own words
PLAN_FIELDS = ("title", "kind", "limit", "group", "buyer_words", "returned_as", "items", "rules")  # a part is planned again when one differs
SETTLED = ("fixed", "left")  # how a finding the answer was applied to can end


@dataclass(frozen=True)
class Answer:
    """What the customer sent for one question: the finding it is for, and exactly one of an option's key or their own words."""

    finding: str
    option: str | None = None
    words: str | None = None


def answerable(record: Rec) -> str:
    """"" when a question of this stored outline can be answered; else the reason in plain words."""
    rep = sub(record, "repair")
    if not sub(rep, "after") or not isinstance(rep.get("findings"), list) or not sub(record, "resume"):
        return f"outline {text(record, 'id')} was made before answers were supported"
    return ""


def check_answer(record: Rec, *, finding: str, option: str | None, words: str | None) -> Rec:
    """The open question this answer is for. OutlineError (what was wrong and what to send instead) when it cannot be one."""
    why = answerable(record)
    if why:
        raise OutlineError(f"{why}: make the outline again")
    asked = recs(record, "questions")
    q = next((x for x in asked if x.get("finding") == finding), None)
    if q is None:
        have = ", ".join(text(x, "finding") for x in asked)
        raise OutlineError(f"finding: {finding!r} has no open question in outline {text(record, 'id')}; "
                           + (f"send one of the findings that have an open question: {have}" if have else "this outline has no open question"))
    if (option is None) == (words is None):
        raise OutlineError("option and words: send exactly one of them, option (the key of one of the question's options) "
                           "or words (the customer's own words)")
    if option is not None:
        keys = recs(q, "options")
        if option not in [text(o, "key") for o in keys]:
            raise OutlineError(f"option: {option!r} is not an option of this question; send one of: "
                               + "; ".join(f"{text(o, 'key')} ({text(o, 'label')})" for o in keys))
    elif not 1 <= len((words or "").strip()) <= MAX_WORDS:
        raise OutlineError(f"words: it is {len((words or '').strip())} characters; send 1 to {MAX_WORDS} characters of the customer's own words")
    return q


def _found(record: Rec) -> Rec | None:
    """The parts the buyer prescribes, as step 1b gave them (None when the step had failed)."""
    pres = sub(record, "prescribed")
    if text(pres, "answer") == "not found":
        return None
    return {"prescribed": text(pres, "answer"), "why": text(sub(record, "resume"), "found_why"),
            "parts": as_list({k: v for k, v in q.items() if k != "label"} for q in recs(pres, "found"))}


def _resumed(record: Rec, g: Gathered, asker: Asker) -> Run:
    """The run as it stood when the outline was made, as far as the record and the bid show it."""
    resume, rep = sub(record, "resume"), sub(record, "repair")
    after = sub(rep, "after")
    asker.faults = copy.deepcopy(recs(record, "faults"))
    asker.calls = Counter({k: n for k, n in sub(record, "calls").items() if isinstance(n, int)})
    run = Run(text(record, "about"), g, asker, found=_found(record), found_problems=strs(sub(record, "prescribed"), "problems"))
    run.structure = {**({"source": text(resume, "structure_source")} if resume.get("structure_source") else {}),
                     **({"why": text(resume, "structure_why")} if resume.get("structure_why") else {}),
                     "attachments": items(resume, "attachments"), "returned_as": items(after, "returned_as")}
    run.structure_problems = strs(resume, "structure_problems")
    run.answers = copy.deepcopy(recs(record, "answers"))
    return run


def _draft(record: Rec, g: Gathered, q: Rec) -> Draft:
    """The draft as the repair left it, with its findings, changes, refusals and counters; the question asked leaves the open ones."""
    rep, resume = sub(record, "repair"), sub(record, "resume")
    after = copy.deepcopy(sub(rep, "after"))
    d = Draft(recs(after, "parts"), recs(after, "groups"), items(after, "returned_as"), items(after, "not_parts"),
              {lab: rec_of(e) for lab, e in sub(after, "placements").items()}, items(resume, "attachments"), strs(after, "criteria_whole"),
              items_info(g), g.headings, g.units_by_doc)
    d.findings = {text(f, "id"): f for f in copy.deepcopy(recs(rep, "findings"))}
    d.model_ids = [i for i, f in d.findings.items() if text(f, "check").startswith("M")]
    d.changes, d.refusals = copy.deepcopy(recs(rep, "changes")), copy.deepcopy(recs(rep, "refusals"))
    d.questions = [copy.deepcopy(x) for x in recs(record, "questions") if x is not q]
    d.n_added, d.n_removed, d.n_moved = number(rep, "places_added"), number(rep, "places_removed"), number(rep, "items_moved")
    d.moved, d.gone = set(strs(resume, "moved")), {k: str(v) for k, v in sub(resume, "gone").items()}
    return d


def _given(d: Draft, q: Rec, *, option: str | None, words: str | None) -> str:
    """The answered finding is open again and carries the answer. Returns the option's label, or the customer's words."""
    f = d.findings[text(q, "finding")]
    label = next((text(o, "label") for o in recs(q, "options") if text(o, "key") == option), "")
    part = d.part(option)
    said = f"{option} {text(part, 'title') if part else label}" if option is not None else (words or "").strip()
    f["state"] = "open"
    f.pop("reason", None)
    f["answer"] = {"question": text(q, "question"), "options": as_list(copy.deepcopy(recs(q, "options"))), "text": said}
    return label if option is not None else said


def _outcome(d: Draft, finding: str, *, refused_from: int) -> str:
    """How the answered finding ended: fixed or left. OutlineError when it is still open or not settled."""
    state = text(d.findings[finding], "state")
    if state in SETTLED:
        return state
    last = [text(r, "message") for r in d.refusals[refused_from:]][-3:]
    raise OutlineError(f"the answer could not be applied: finding {finding} is {state} after the repair turns"
                       + (f"; the last refusals: {' | '.join(last)}" if last else "; no call settled it"))


async def _plan_changed(run: Run, was: dict[str, Rec]) -> None:
    """Each part keeps its stored plan, unless it is new or what the plan was written from differs."""
    again: list[Rec] = []
    for p in run.parts:
        k = text(p, "key")
        old = was.get(k)
        if old is not None and all(part_record(run, p).get(f) == old.get(f) for f in PLAN_FIELDS):
            run.plans[k] = {"plan": old.get("plan"), "check": as_list(strs(old, "plan_faults")), "first": []}
        else:
            again.append(p)
    await plan_parts(run, again)


async def answer_question(client: CompletionClient, ledger: Ledger, view: View, *, record: Rec, answer: Answer,
                          progress: Callable[[str], None] | None = None) -> Rec:
    """The record of the outline after the customer's answer to one open question (no `id`: the caller stores it).

    OutlineError when the answer cannot be one (`check_answer`), when the bid changed since the outline was made, when an internal
    fact reaches a prompt, or when the answer could not be applied. Nothing is stored here."""
    finding, option, words = answer.finding, answer.option, answer.words
    q = check_answer(record, finding=finding, option=option, words=words)
    g = gather(ledger.bid, ledger, view)
    if fingerprint(g, view) != text(record, "built_from"):
        raise OutlineError(f"the bid changed since outline {text(record, 'id')} was made: make the outline again, then answer")
    texts, names = internal_guard(ledger, g)
    run = _resumed(record, g, Asker(client, texts, names, progress))
    d = _draft(record, g, q)
    label = _given(d, q, option=option, words=words)
    changed, refused = len(d.changes), len(d.refusals)
    rep = sub(record, "repair")
    turns = await repair_turns(run.asker, d, step="7-answer", purpose=P_ANSWER, saying="Applying your answer")
    state = _outcome(d, finding, refused_from=refused)
    run.repair = report(d, sub(rep, "before"), recs(rep, "review_dropped"), turns=number(rep, "turns") + turns)
    take_draft(run, d)
    run.answers.append({"finding": finding, "question": text(q, "question"), "option": option or "", "answer": label, "state": state,
                        "did": [text(c, "did") for c in d.changes[changed:]]})
    run.answered_from = text(record, "id")
    sort_items(run)
    run.asker.say("Writing the parts that changed")
    await _plan_changed(run, {text(p, "key"): p for p in recs(record, "parts")})
    run.asker.say("Putting the outline together")
    add_totals(run)
    return record_of(run, client, view)
