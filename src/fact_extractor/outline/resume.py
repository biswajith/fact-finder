"""What answering a question and changing the outline in words share: the run and the draft rebuilt from a stored outline, the
check that the bid has not changed since, the repair agent's turns on one finding of the customer's words, and the outline made
again from the draft (no part is planned: the outline is the proposal outline only).

Nothing here asks a model but `words_turns` (the repair agent). Refusals are strict
(`OutlineError`); nothing is stored here.
"""

from __future__ import annotations

import copy
from collections import Counter
from collections.abc import Mapping

from ..domain.records import Rec, as_list, items, number, rec_of, recs, strs, sub, text
from ..ledger import Ledger
from ..matrix import View
from ..matrix.model import WHOLE
from .asking import Asker
from .draft import Draft
from .errors import OutlineError
from .fields import planning_of
from .gather import Gathered, gather, made_from
from .repair import report, repair_turns, revalidate_questions
from .run import add_totals, items_info, part_record, plan_parts, sort_items, take_draft
from .state import Run

PLAN_FIELDS = ("title", "kind", "limit", "group", "buyer_words", "purpose", "tables", "returned_as", "returned_purpose", "items", "also",
               "criteria", "rules", "guidance")  # a part is planned again when one differs
EMPTY_WHEN_MISSING = ("guidance",)  # fields a record made before they existed does not have: read as []
SETTLED = ("fixed", "left")  # how a finding of the customer's words can end
ASKED = ("the outline's repair step asked a question instead of carrying out the instruction ({question}), so nothing was changed: "
         "say the change more exactly, naming the part or item and where it should go, and send it again")


def closed_answers(record: Rec, closed: Mapping[str, Rec]) -> list[Rec]:
    """The answers that closed questions of the record with no change, as `answers` entries (changed false)."""
    return [{"finding": text(q, "finding"), "question": text(q, "question"), "option": text(closed[text(q, "finding")], "option"),
             "answer": text(closed[text(q, "finding")], "answer"), "state": "left", "did": [], "changed": False}
            for q in recs(record, "questions") if text(q, "finding") in closed]


def open_questions(record: Rec, closed: Mapping[str, Rec]) -> list[Rec]:
    """The record's questions that are still open: those not closed by an answer that changed nothing (`stored.closed_questions`)."""
    return [q for q in recs(record, "questions") if text(q, "finding") not in closed]


def found_of(record: Rec) -> Rec | None:
    """The parts the buyer prescribes, as step 1b gave them (None when the step had failed)."""
    pres = sub(record, "prescribed")
    if text(pres, "answer") == "not found":
        return None
    return {"prescribed": text(pres, "answer"), "why": text(sub(record, "resume"), "found_why"),
            "parts": as_list({k: v for k, v in q.items() if k != "label"} for q in recs(pres, "found"))}


def fresh(ledger: Ledger, view: View, record: Rec, *, then: str) -> Gathered:
    """The bid as it is now; OutlineError when it changed since the outline was made (`then` ends the message: what to do next)."""
    g = gather(ledger.bid, ledger, view)
    if not made_from(g, view, record):
        raise OutlineError(f"the bid changed since outline {text(record, 'id')} was made: make the outline again{then}")
    return g


def resumed_run(record: Rec, g: Gathered, asker: Asker, *, closed: Mapping[str, Rec]) -> Run:
    """The run as it stood when the outline was made, as far as the record and the bid show it; the questions closed with no change
    are among its answers, and the customer's instructions and planning fields are the record's."""
    resume, rep = sub(record, "resume"), sub(record, "repair")
    after = sub(rep, "after")
    asker.faults = copy.deepcopy(recs(record, "faults"))
    asker.calls = Counter({k: n for k, n in sub(record, "calls").items() if isinstance(n, int)})
    run = Run(text(record, "about"), g, asker, found=found_of(record), found_problems=strs(sub(record, "prescribed"), "problems"),
              instructions=copy.deepcopy(recs(record, "instructions")), planning=planning_of(record))
    run.structure = {**({"source": text(resume, "structure_source")} if resume.get("structure_source") else {}),
                     **({"why": text(resume, "structure_why")} if resume.get("structure_why") else {}),
                     "attachments": items(resume, "attachments"), "returned_as": items(after, "returned_as")}
    run.structure_problems = strs(resume, "structure_problems")
    run.answers = copy.deepcopy(recs(record, "answers")) + closed_answers(record, closed)
    return run


def draft_of(record: Rec, g: Gathered, *, skip: Rec | None, closed: Mapping[str, Rec]) -> Draft:
    """The draft as the repair left it, with its findings, changes, refusals, counters and the customer's instructions; the question
    `skip` (the one being answered) and the questions closed with no change leave the open ones, and a closed question's finding is
    left as it is, with the answer as the reason."""
    rep, resume = sub(record, "repair"), sub(record, "resume")
    after = copy.deepcopy(sub(rep, "after"))
    d = Draft(recs(after, "parts"), recs(after, "groups"), items(after, "returned_as"), items(after, "not_parts"),
              {lab: rec_of(e) for lab, e in sub(after, "placements").items()}, items(resume, "attachments"),
              items_info(g), g.headings, g.units_by_doc, tables=g.tables, instructions=recs(record, "instructions"))
    d.findings = {text(f, "id"): f for f in copy.deepcopy(recs(rep, "findings"))}
    d.model_ids = [i for i, f in d.findings.items() if text(f, "check").startswith("M")]
    d.changes, d.refusals = copy.deepcopy(recs(rep, "changes")), copy.deepcopy(recs(rep, "refusals"))
    d.questions = [copy.deepcopy(x) for x in open_questions(record, closed) if x is not skip]
    for f, c in closed.items():
        if f in d.findings:
            d.findings[f]["state"], d.findings[f]["reason"] = "left", text(c, "answer")
    d.n_added, d.n_removed, d.n_moved = number(rep, "places_added"), number(rep, "places_removed"), number(rep, "items_moved")
    d.moved, d.gone = set(strs(resume, "moved")), {k: str(v) for k, v in sub(resume, "gone").items()}
    return d


async def words_turns(run: Run, d: Draft, finding: str, *, step: str, purpose: str, saying: str, what: str) -> tuple[str, int]:
    """The repair agent settles the open finding that carries the customer's words: (how it ended, the turns used). OutlineError when
    it is still open or not settled; `what` is that message, with {finding}, {state} and {last} (the last refusals, or that no call
    settled it) filled in. OutlineError `ASKED` when the agent asked the customer instead: only an instruction can end so (a question
    on an answered finding is refused, `edits.ask_customer`)."""
    refused = len(d.refusals)
    turns = await repair_turns(run.asker, d, step=step, purpose=purpose, saying=saying)
    return words_end(d, finding, refused=refused, what=what), turns


def words_end(d: Draft, finding: str, *, refused: int, what: str) -> str:
    """How the finding of the customer's words ended ("fixed" or "left"); OutlineError as `words_turns` says. `refused`: where the
    refusals of these turns start in `d.refusals`."""
    state = text(d.findings[finding], "state")
    if state in SETTLED:
        return state
    if state == "asked":
        q = next((q for q in d.questions if q.get("finding") == finding), {})
        raise OutlineError(ASKED.format(question=f'it asked: "{text(q, "question")}"'))
    last = [text(r, "message") for r in d.refusals[refused:]][-3:]
    raise OutlineError(what.format(finding=finding, state=state,
                                   last=f"; the last refusals: {' | '.join(last)}" if last else "; no call settled it"))


async def remade(run: Run, d: Draft, record: Rec, *, turns: int) -> None:
    """The run of the outline the customer's answer, instruction or withdrawal changed: the questions checked again, the run brought
    up to the draft. No part is planned again."""
    rep = sub(record, "repair")
    revalidate_questions(d)
    run.repair = report(d, sub(rep, "before"), recs(rep, "review_dropped"), turns=number(rep, "turns") + turns)
    take_draft(run, d)
    run.answered_from = text(record, "id")
    sort_items(run)
    run.asker.say("Putting the outline together")
    add_totals(run)


# ---- kept for the content-outline tool
def mains_of(record: Rec) -> dict[str, str]:
    """label -> where the stored outline answers the item in full, in words (as the plan of a part that only mentions it was shown).
    Kept for the content-outline tool; the proposal outline does not call it (docs/outline-proposal-only-spec.md)."""
    names = {text(p, "key"): text(p, "title") for p in [*recs(record, "parts"), *recs(record, "groups")]}
    out: dict[str, str] = {}
    for x in recs(record, "items"):
        m = text(x, "main")
        out[text(x, "label")] = "the whole response" if m == WHOLE else f"{m} {names[m]}" if m in names else m
    return out


def same_input(run: Run, p: Rec, *, old: Rec, mains: Mapping[str, str]) -> bool:
    """Whether the part's plan would be written from what the stored part's plan was: the same fields, and every item only mentioned
    here answered in full at the same place. Kept for the content-outline tool; the proposal outline does not call it (docs/outline-proposal-only-spec.md)."""
    now = part_record(run, p)
    if any(now.get(f, [] if f in EMPTY_WHEN_MISSING else None) != old.get(f, [] if f in EMPTY_WHEN_MISSING else None) for f in PLAN_FIELDS):
        return False
    return all(run.main_words(x) == mains.get(x.label) for x in run.also_items[text(p, "key")])


async def plan_changed(run: Run, record: Rec) -> None:
    # Kept for the content-outline tool; the proposal outline does not call it (docs/outline-proposal-only-spec.md).
    """Each part keeps its stored plan, unless it is new or what the plan was written from differs."""
    was = {text(p, "key"): p for p in recs(record, "parts")}
    mains = mains_of(record)
    again: list[Rec] = []
    for p in run.parts:
        old = was.get(text(p, "key"))
        if old is not None and same_input(run, p, old=old, mains=mains):
            run.plans[text(p, "key")] = {"plan": old.get("plan"), "check": as_list(strs(old, "plan_faults")), "first": []}
        else:
            again.append(p)
    await plan_parts(run, again)
