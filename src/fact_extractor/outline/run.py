"""The whole outline, from the bid's stored facts to the record that is stored: the steps of docs/outline-how-it-works.md in order.

`make_outline` gathers (code), finds the parts the buyer prescribes, asks for the structure, places every item, checks and repairs the
draft, plans each part and writes the outline as text. Every model answer is checked strictly: a wrong answer is asked for again once
with what was wrong, never repaired in code. The record it returns is not stored here (`stored.store_outline` does that).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Sequence
from datetime import datetime, timezone

from ..domain.records import Rec, as_list, items, recs, strs, text
from ..domain.types import Json
from ..ledger import Ledger
from ..llm.completion import CompletionClient
from ..matrix import View
from .asking import Asker
from .draft import Draft
from .errors import OutlineError
from .gather import LABEL, Entry, Gathered, fingerprint, gather, internal_guard, one_line
from .placing import BATCH, bucket, check_placements, place_input
from .planning import PLAN_AT_ONCE, check_plan, plan_input
from .prescribed import check_found, find_input, found_from_reading, prescribed_parts
from .render import render_outline
from .repair import repair_outline
from .shaping import check_criteria, check_structure, criteria_answers, groups_of, labels_of, returned_by_part, structure_input
from .state import BUCKETS, Run
from .texts import FIND, P_FIND, P_PLACE, P_PLACE_AGAIN, P_PLAN, P_PLAN_AGAIN, P_STRUCTURE, PLACE, PLAN, STRUCTURE

NOTHING = "the call gave nothing usable"  # a part's plan
NO_FIND = "the find call gave nothing usable"
NO_STRUCTURE = "the structure call gave nothing usable"


def _ask_again(user: str, raw: str, problems: Sequence[str]) -> str:
    """The same question with the earlier answer and exactly what was wrong with it."""
    return (user + "\n\nYOUR EARLIER ANSWER\n" + (raw or "(empty)")
            + "\n\nFAULTS IN YOUR EARLIER ANSWER (answer again in full, with these put right and nothing else changed):\n"
            + "\n".join(problems))


# ---- step 1b: the parts the buyer prescribes
async def _find(run: Run, view: View) -> None:
    g, asker = run.gathered, run.asker
    user = find_input(g.buyer_docs, g.units_by_doc)
    refs = {f"d{d.no}:{u['id']}" for d in g.buyer_docs for u in g.units_by_doc.get(d.no, [])}
    if view.parts:
        run.found = found_from_reading(view.parts, g.units_by_doc)
        for q in recs(run.found, "parts"):
            run.found_problems += [f'part "{q["title"]}": cite {c} is not a line of the documents' for c in strs(q, "cite") if c not in refs]
        for p in run.found_problems:
            asker.fault("1b-find", p)
        return
    found, raw = await asker.call("1b-find", FIND, user, purpose=P_FIND)
    problems = check_found(found, refs) if found else [NO_FIND]
    if problems:
        for p in problems:
            asker.fault("1b-find", f"first pass: {p}")
        found, raw = await asker.call("1b-find-again", FIND, _ask_again(user, raw, problems), purpose=P_FIND)
        problems = check_found(found, refs) if found else [NO_FIND]
        for p in problems:
            asker.fault("1b-find", p)
        if problems:
            found = None  # the run goes on with no prescribed outline
    run.found, run.found_problems = found, problems


# ---- step 2: the structure
def _structure_checks(run: Run, st: Rec | None) -> tuple[list[str], list[str]]:
    c_labels = [x.label for x in run.gathered.criteria]
    return (check_structure(st, c_labels, run.found) if st else [NO_STRUCTURE],
            check_criteria(st, c_labels) if st else [])


async def _structure(run: Run) -> None:
    asker = run.asker
    user = structure_input(run.about, run.gathered, run.found)
    st, raw = await asker.call("2-structure", STRUCTURE, user, purpose=P_STRUCTURE)
    problems, crit = _structure_checks(run, st)
    if problems or crit:
        for p in problems + crit:
            asker.fault("2-structure", f"first pass: {p}")
        st, raw = await asker.call("2-structure-again", STRUCTURE, _ask_again(user, raw, problems + crit), purpose=P_STRUCTURE)
        problems, crit = _structure_checks(run, st)
    for p in problems + crit:  # a fault of the criteria answer is reported and counted but does not stop the run
        asker.fault("2-structure", p)
    run.structure, run.structure_problems, run.criteria_problems = st or {}, problems, crit
    run.parts = [p for p in recs(run.structure, "parts") if isinstance(p.get("key"), str)]
    if problems or not run.parts:
        raise OutlineError("the outline could not be made: " + "; ".join((problems or ["no parts"])[:3]))


def _buyer_words(run: Run) -> None:
    """Each part carries the buyer's own words for the prescribed items it comes from and the files it is returned as, so the placing and
    planning steps read what the buyer says is answered there."""
    said = {lab: one_line(str(q.get("contains") or "")) for lab, q in prescribed_parts(run.found)}
    files = recs(run.structure, "returned_as")
    for p in run.parts:
        labs = labels_of(p.get("from")) + [q.get("label") for q in files if p.get("key") in labels_of(q.get("parts"))]
        p["buyer_words"] = " / ".join(dict.fromkeys(said[x] for x in labs if isinstance(x, str) and said.get(x)))


def _settle_structure(run: Run) -> None:
    run.returned = returned_by_part(run.structure)
    _buyer_words(run)
    run.groups = groups_of(run.structure)
    run.placed = criteria_answers(run.structure, [x.label for x in run.gathered.criteria])  # criteria are decided in step 2


# ---- steps 3 and 4: where each item is answered
async def _place_batch(run: Run, n: int, batch: list[Entry]) -> tuple[dict[str, Rec], dict[str, str], dict[str, str]]:
    """One batch: (the good placements, the faults of the first ask, the faults that remain after asking again)."""
    asker = run.asker
    keys, gkeys = [text(p, "key") for p in run.parts], [text(g, "key") for g in run.groups]
    asked = [x.label for x in batch]
    ans, _ = await asker.call(f"3-place-batch{n}", PLACE, place_input(run.parts, run.groups, batch, returned=run.returned), purpose=P_PLACE)
    good, faults = check_placements(ans or {}, asked, part_keys=keys, group_keys=gkeys)
    if ans is None:
        faults = {lab: "no answer (the call failed or was not JSON)" for lab in asked}
    first, again_faults = dict(faults), dict[str, str]()
    if faults and any(not k.startswith("?") for k in faults):
        redo = [x for x in batch if x.label in faults]
        user = place_input(run.parts, run.groups, redo, faults=dict(faults), returned=run.returned)
        ans2, _ = await asker.call(f"3-place-again{n}", PLACE, user, purpose=P_PLACE_AGAIN)
        good2, again_faults = check_placements(ans2 or {}, [x.label for x in redo], part_keys=keys, group_keys=gkeys)
        if ans2 is None:
            again_faults = {x.label: "no answer on the second ask" for x in redo}
        good.update(good2)
    return good, first, again_faults


async def _place(run: Run) -> None:
    items_ = run.gathered.answer_items
    run.asker.say(f"Placing {len(items_)} items in {len(run.parts)} parts")
    batches = [items_[i:i + BATCH] for i in range(0, len(items_), BATCH)]
    for good, first, after in await asyncio.gather(*(_place_batch(run, n, b) for n, b in enumerate(batches, 1))):
        run.placed.update(good)
        run.first_faults.update(first.values())
        run.final_faults.update(after.values())
    for why, n in run.first_faults.items():
        run.asker.fault("4-check", f"first pass: {why} x{n}")


# ---- step 4b: check and repair
def items_info(g: Gathered) -> dict[str, Rec]:
    """What the repair agent and the reviewers are shown of each item: its heading, its text, its list and what the matrix says."""
    return {x.label: {"heading": x.heading, "text": one_line(x.item.text), "kind": x.item.list, "hint": x.hint} for x in g.items}


def take_draft(run: Run, draft: Draft) -> None:
    """The outline as the repair left it becomes the run's parts, groups, placements and structure."""
    s = run.structure
    run.parts, run.groups, run.placed, run.questions = draft.parts, draft.groups, draft.placements, draft.questions
    run.moved, run.gone = sorted(draft.moved), dict(draft.gone)
    s.update({"parts": as_list(draft.parts), "groups": as_list(draft.groups), "returned_as": draft.returned_as,
              "not_parts": draft.not_parts, "criteria_whole": as_list(draft.criteria_whole)})
    run.returned = returned_by_part(s)


async def _repair(run: Run) -> None:
    g, s = run.gathered, run.structure
    draft = Draft(run.parts, run.groups, items(s, "returned_as"), items(s, "not_parts"), run.placed, items(s, "attachments"),
                  strs(s, "criteria_whole"), items_info(g), g.headings, g.units_by_doc)
    run.repair = await repair_outline(run.asker, draft)
    take_draft(run, draft)


# ---- step 5: what to write in each part
def sort_items(run: Run) -> None:
    """Which items sit in each part, which are rules of a group, and the bucket each went to."""
    run.part_items = {text(p, "key"): [] for p in run.parts}
    run.group_rules = {text(g, "key"): [] for g in run.groups}
    gkeys = list(run.group_rules)
    for x in run.gathered.items:
        p = run.placed.get(x.label)
        if not p:
            continue
        run.where[x.label] = bucket(strs(p, "places"), text(p, "status"), gkeys)
        for k in strs(p, "places"):
            (run.part_items if k in run.part_items else run.group_rules).get(k, []).append(x)
    run.still = [x.label for x in run.gathered.items if x.label not in run.placed]


def _plan_checks(part: Rec, plan: Rec | None, *, entries: Sequence[Entry], rules: Sequence[Entry]) -> list[str]:
    if not plan:
        return [NOTHING]
    return check_plan(plan, [x.label for x in entries], text(part, "kind"), rule_labels=[x.label for x in rules])


async def plan_part(run: Run, part: Rec, sem: asyncio.Semaphore) -> None:
    k = text(part, "key")
    async with sem:
        entries = run.part_items[k]
        g = next((g for g in run.groups if k in labels_of(g.get("parts"))), None)
        rules = run.group_rules.get(text(g, "key"), []) if g else []
        user = plan_input(part, entries, run.gathered.headings, group=g, rules=rules, returned=run.returned.get(k, []))
        ans, raw = await run.asker.call(f"5-plan-{k}", PLAN, user, purpose=P_PLAN)
        check = _plan_checks(part, ans, entries=entries, rules=rules)
        first: list[str] = []
        if check:  # asked again once, the second answer is the one kept
            first = check
            ans, _ = await run.asker.call(f"5-plan-again-{k}", PLAN, _ask_again(user, raw, check), purpose=P_PLAN_AGAIN)
            check = _plan_checks(part, ans, entries=entries, rules=rules)
        run.plans[k] = {"plan": ans, "check": as_list(check), "first": as_list(first)}


async def _plan(run: Run) -> None:
    run.asker.say(f"Writing what goes in each of the {len(run.parts)} parts")
    await plan_parts(run, run.parts)


async def plan_parts(run: Run, parts: Sequence[Rec]) -> None:
    """Plan these parts, a few at a time, and keep the faults of each in the order of the parts."""
    sem = asyncio.Semaphore(PLAN_AT_ONCE)
    await asyncio.gather(*(plan_part(run, p, sem) for p in parts))
    for p in parts:  # in the order of the parts, not of the answers
        k = text(p, "key")
        for c in strs(run.plans[k], "first"):
            run.asker.fault(f"5-plan-{k}", f"first pass: {c}")
        for c in strs(run.plans[k], "check"):
            run.asker.fault(f"5-plan-{k}", c)


# ---- step 6: the record
def add_totals(run: Run) -> None:
    for lst in LABEL:
        labs = [x.label for x in run.gathered.items if x.item.list == lst]
        n = {b: sum(1 for lab in labs if run.where.get(lab) == b) for b in BUCKETS}
        n["not_placed"] = sum(1 for lab in labs if lab in run.still)
        if sum(n.values()) != len(labs):
            raise OutlineError(f"the {lst} counts do not add up: {len(labs)} items, {n}")
        run.totals[lst] = {"total": len(labs), **n}


def _item_record(run: Run, x: Entry) -> Rec:
    p = run.placed.get(x.label)
    return {"label": x.label, "key": x.item.key, "list": x.item.list, "text": x.item.text, "fact_ids": [*x.item.fact_ids],
            "heading": x.heading, "places": as_list(strs(p, "places")) if p else [], "status": text(p, "status") if p else "",
            "reason": text(p, "reason") if p else "", "where": run.where.get(x.label, "not_placed")}


def part_record(run: Run, p: Rec) -> Rec:
    k = text(p, "key")
    g = next((g for g in run.groups if k in labels_of(g.get("parts"))), None)
    pl = run.plans.get(k, {})
    return {"key": k, "title": text(p, "title"), "kind": text(p, "kind"), "proposed": p.get("proposed") is True, "limit": text(p, "limit"),
            "from": as_list(labels_of(p.get("from"))), "group": text(g, "key") if g else "", "buyer_words": text(p, "buyer_words"), "returned_as": as_list(run.returned.get(k, [])),
            "items": [x.label for x in run.part_items[k]], "rules": [x.label for x in run.group_rules.get(text(g, "key"), [])] if g else [],
            "plan": pl.get("plan"), "plan_faults": as_list(strs(pl, "check"))}


def record_of(run: Run, client: CompletionClient, view: View) -> Rec:
    """The record of a finished run. `run.answers` and `run.answered_from` are for an outline made from another by the customer's
    answer (`answer.py`); the "resume" part is what that step needs besides the repair's last snapshot."""
    found = run.found or {}
    st = run.structure
    repair: Json = {k: v for k, v in run.repair.items() if k not in ("counts", "before_titles", "after_titles")} if run.repair else None
    return {"about": run.about, "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "built_from": fingerprint(run.gathered, view), "model": str(getattr(client, "model", "")),
            "parts": [part_record(run, p) for p in run.parts], "groups": as_list(run.groups),
            "not_parts": items(run.structure, "not_parts"), "returned_as": items(run.structure, "returned_as"), "items": [_item_record(run, x) for x in run.gathered.items],
            "due": run.gathered.due, "totals": dict(run.totals), "questions": as_list(run.questions), "repair": repair, "faults": as_list(run.asker.faults),
            "calls": dict(run.asker.calls),
            "prescribed": {"answer": found.get("prescribed", "not found"), "parts": len(items(found, "parts")), "problems": as_list(run.found_problems),
                           "found": [{"label": lab, **q} for lab, q in prescribed_parts(run.found)]},
            "answers": as_list(run.answers), "answered_from": run.answered_from,
            "resume": {"attachments": items(st, "attachments"), "found_why": text(found, "why"), "structure_source": text(st, "source"),
                       "structure_why": text(st, "why"), "structure_problems": as_list(run.structure_problems),
                       "moved": as_list(run.moved), "gone": dict(run.gone)},
            "markdown": render_outline(run)}


async def make_outline(client: CompletionClient, ledger: Ledger, view: View, *, about: str,
                       progress: Callable[[str], None] | None = None) -> Rec:
    """The record of an outline of the bid's response (no `id`: the caller stores it). `progress` is told each step in plain words.

    OutlineError when an internal fact reaches a prompt, when the structure cannot be settled (asked twice), or when the counts of the
    lists do not add up. Faults of other steps are kept in the record's `faults`."""
    g: Gathered = gather(ledger.bid, ledger, view)
    texts, names = internal_guard(ledger, g)
    run = Run(about, g, Asker(client, texts, names, progress))
    run.asker.say(f"Reading the bid: {len(g.items)} items to place")
    run.asker.say("Finding the parts of the response")
    await _find(run, view)
    await _structure(run)
    _settle_structure(run)
    await _place(run)
    await _repair(run)
    sort_items(run)
    await _plan(run)
    run.asker.say("Putting the outline together")
    add_totals(run)
    return record_of(run, client, view)
