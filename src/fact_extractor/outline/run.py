"""The whole outline, from the bid's stored facts to the record that is stored: the steps of docs/outline-how-it-works.md in order.

`make_outline` gathers (code), finds the parts the buyer prescribes, asks for the structure, places every item, checks and repairs the
draft and writes the outline as text. It is the proposal outline only: the plan of each part (`plan_parts`) is not run. As it goes it says each step in plain words and shows the outline as it is
built (`building.py`). Every model answer is checked strictly: a wrong answer is asked for again once with what was wrong, never
repaired in code. The record it returns is not stored here (`stored.store_outline` does that).
"""

from __future__ import annotations

import asyncio
import copy
from collections.abc import Sequence
from datetime import datetime, timezone

from ..domain.records import Rec, as_list, items, recs, strs, text
from ..domain.types import Json
from ..ledger import Ledger
from ..llm.completion import CompletionClient
from ..matrix import View
from .asking import Asker, Watch
from .building import item_view, prescribed_event, read_event, show_items, show_parts, written_event
from .draft import Draft, part_tables
from .errors import OutlineError
from .fields import owners_kept, part_fields
from .gather import LABEL, Entry, Gathered, fingerprint, gather, internal_guard, one_line
from .instructions import guidance_by_part
from .placing import BATCH, bucket, check_placements, place_input
from .planning import PLAN_AT_ONCE, PlanView, check_plan, plan_input
from .prescribed import check_found, find_input, found_from_reading, prescribed_parts
from .render import render_outline
from .repair import repair_outline
from .shaping import FormRows, check_structure, form_rows, groups_of, labels_of, returned_by_part, structure_input
from .state import BUCKETS, Run
from .texts import FIND, P_FIND, P_PLACE, P_PLACE_AGAIN, P_PLAN, P_PLAN_AGAIN, P_STRUCTURE, PLACE, PLAN, STRUCTURE

VERSION = 3  # of the record: parts have no plan, plan_faults or guidance (2: questions carry their changes, parts their main items, mentions and statements; no version is 1)
NOTHING = "the call gave nothing usable"  # a part's plan
NO_FIND = "the find call gave nothing usable"
NO_STRUCTURE = "the structure call gave nothing usable"
STAGES = ("Reading what the buyer asks for", "Finding the parts of the response", "Placing each requirement in a part",
          "Checking the outline and putting it right", "Putting the outline together")  # the heads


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
def _structure_checks(run: Run, st: Rec | None) -> list[str]:
    return check_structure(st, run.found, run.gathered.headings) if st else [NO_STRUCTURE]


async def _structure(run: Run) -> None:
    asker = run.asker
    user = structure_input(run.about, run.gathered, run.found)
    st, raw = await asker.call("2-structure", STRUCTURE, user, purpose=P_STRUCTURE)
    problems = _structure_checks(run, st)
    if problems:
        for p in problems:
            asker.fault("2-structure", f"first pass: {p}")
        st, raw = await asker.call("2-structure-again", STRUCTURE, _ask_again(user, raw, problems), purpose=P_STRUCTURE)
        problems = _structure_checks(run, st)
    for p in problems:
        asker.fault("2-structure", p)
    run.structure, run.structure_problems = st or {}, problems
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


def tables_of(run: Run, draft: Draft | None = None) -> dict[str, list[str]]:
    """part key -> the T refs of the buyer's tables it is sent back as (the structure's "send back" attachments), followed through
    the parts the repair merged or removed into another."""
    keys = [text(p, "key") for p in run.parts]
    return part_tables(items(run.structure, "attachments"), dict(draft.gone) if draft else {}, keys)


def rows_of(run: Run) -> dict[str, FormRows]:
    """part key -> the rows of its form, as every step is shown them."""
    return form_rows(run.part_tables, run.gathered.tables)


def _settle_structure(run: Run) -> None:
    run.returned = returned_by_part(run.structure)
    _buyer_words(run)
    run.groups = groups_of(run.structure)
    run.part_tables = tables_of(run)


def _head(run: Run, k: int) -> None:
    """The head line of stage k of a full run (`STAGES`)."""
    run.asker.step(k, len(STAGES), STAGES[k - 1])


def _plural(n: int, one: str, many: str) -> str:
    return f"{n or 'no'} {one if n == 1 else many}"


def _say_read(run: Run) -> None:
    """What the buyer asks for, in numbers: the items of each list and the submission and layout rules; said, and shown."""
    g = run.gathered
    n = {lst: sum(1 for x in g.items if x.item.list == lst) for lst in LABEL}
    run.asker.say(f"Found {_plural(n['requirement'], 'requirement', 'requirements')}, "
                  f"{_plural(n['gate'], 'pass/fail condition', 'pass/fail conditions')}, "
                  f"{_plural(n['criterion'], 'scoring criterion', 'scoring criteria')} and "
                  f"{_plural(len(g.layout_facts), 'rule', 'rules')} on submission and layout")
    run.asker.show(read_event({"requirements": n["requirement"], "gates": n["gate"], "criteria": n["criterion"],
                               "rules": len(g.layout_facts)}))


def _say_found(run: Run) -> None:
    found = prescribed_parts(run.found)
    run.asker.say(f"The buyer sets out {_plural(len(found), 'part', 'parts')} of the response")
    run.asker.show(prescribed_event(text(q, "title") for _, q in found))


def _say_parts(run: Run) -> None:
    """How many parts the response has, how many were added to the buyer's, and each part's title in order; then every part shown."""
    n, added = len(run.parts), sum(1 for p in run.parts if p.get("proposed") is True)
    run.asker.say(f"The response has {_plural(n, 'part', 'parts')}" + (f", {added} of them added to the buyer's" if added else ""))
    for i, p in enumerate(run.parts, 1):
        run.asker.say(f"Part {i} of {n}: {text(p, 'title')}")
    show_parts(run.asker, run.parts, run.groups)


# ---- steps 3 and 4: where each item is answered
async def _place_batch(run: Run, name: str, batch: list[Entry], *, criteria: bool) -> tuple[dict[str, Rec], dict[str, str], dict[str, str]]:
    """One batch: (the good placements, the faults of the first ask, the faults that remain after asking again). A batch holds
    requirements and pass/fail conditions, or only evaluation statements (`criteria`)."""
    asker = run.asker
    keys, gkeys = [text(p, "key") for p in run.parts], [text(g, "key") for g in run.groups]
    asked = [x.label for x in batch]
    crit = asked if criteria else []
    rows = rows_of(run)
    user = place_input(run.parts, run.groups, batch, returned=run.returned, rows=rows)
    ans, _ = await asker.call(f"3-place-{name}", PLACE, user, purpose=P_PLACE)
    good, faults = check_placements(ans or {}, asked, part_keys=keys, group_keys=gkeys, criteria=crit)
    if ans is None:
        faults = {lab: "no answer (the call failed or was not JSON)" for lab in asked}
    first, again_faults = dict(faults), dict[str, str]()
    if faults and any(not k.startswith("?") for k in faults):
        redo = [x for x in batch if x.label in faults]
        user = place_input(run.parts, run.groups, redo, faults=dict(faults), returned=run.returned, rows=rows)
        ans2, _ = await asker.call(f"3-place-again-{name}", PLACE, user, purpose=P_PLACE_AGAIN)
        good2, again_faults = check_placements(ans2 or {}, [x.label for x in redo], part_keys=keys, group_keys=gkeys, criteria=crit)
        if ans2 is None:
            again_faults = {x.label: "no answer on the second ask" for x in redo}
        good.update(good2)
    return good, first, again_faults


async def _place(run: Run) -> None:
    """The requirements and pass/fail conditions in batches, and the evaluation statements in batches of their own. The batches run at
    the same time; each one's placements are shown as it finishes, and taken into the run in the order of the batches once all have."""
    items_, crit = run.gathered.answer_items, run.gathered.place_criteria
    run.asker.say(f"Placing {len(items_) + len(crit)} items in {len(run.parts)} parts")
    asks = [(f"batch{n}", items_[i:i + BATCH], False) for n, i in enumerate(range(0, len(items_), BATCH), 1)]
    asks += [(f"criteria{n}", crit[i:i + BATCH], True) for n, i in enumerate(range(0, len(crit), BATCH), 1)]
    info, groups = items_info(run.gathered), [text(g, "key") for g in run.groups]

    async def shown(name: str, batch: list[Entry], criteria: bool) -> tuple[dict[str, Rec], dict[str, str], dict[str, str]]:
        got = await _place_batch(run, name, batch, criteria=criteria)
        if run.asker.building:
            show_items(run.asker, [item_view(lab, p, info[lab], groups=groups) for lab, p in got[0].items()])
        return got

    for good, first, after in await asyncio.gather(*(shown(name, b, c) for name, b, c in asks)):
        run.placed.update(good)
        run.first_faults.update(first.values())
        run.final_faults.update(after.values())
    for why, n in run.first_faults.items():
        run.asker.fault("4-check", f"first pass: {why} x{n}")
    asked = [x.label for x in [*items_, *crit]]
    _say_placed(run, asked)
    if run.asker.building:  # what was not placed, once every batch is in
        show_items(run.asker, [item_view(lab, run.placed.get(lab), info[lab], groups=groups) for lab in asked])


def _say_placed(run: Run, asked: Sequence[str]) -> None:
    """What the placing did, in numbers: placed in the response, kept out of it (left out, no response, sending), and not placed."""
    got = [run.placed[lab] for lab in asked if lab in run.placed]
    placed = sum(1 for p in got if strs(p, "places"))
    line = f"Placed {placed} of {len(asked)} items"
    if len(got) > placed:
        line += f"; {len(got) - placed} kept out of the parts"
    if len(asked) > len(got):
        line += f"; {len(asked) - len(got)} not placed"
    run.asker.say(line)


# ---- step 4b: check and repair
def items_info(g: Gathered) -> dict[str, Rec]:
    """What the repair agent and the reviewers are shown of each item: its heading, its text, its list and what the matrix says; and
    its twin's label, which the customer's words may name it by."""
    return {x.label: {"heading": x.heading, "text": one_line(x.item.text), "kind": x.item.list, "hint": x.hint, "twin": x.twin}
            for x in g.items}


def take_draft(run: Run, draft: Draft) -> None:
    """The outline as the repair left it becomes the run's parts, groups, placements and structure."""
    s = run.structure
    run.parts, run.groups, run.placed, run.questions = draft.parts, draft.groups, draft.placements, draft.questions
    run.moved, run.gone = sorted(draft.moved), dict(draft.gone)
    s.update({"parts": as_list(draft.parts), "groups": as_list(draft.groups), "returned_as": draft.returned_as,
              "not_parts": draft.not_parts})
    run.returned = returned_by_part(s)
    run.part_tables = tables_of(run, draft)
    run.instructions = draft.instructions
    run.guidance = guidance_by_part(draft)


async def _repair(run: Run) -> None:
    g, s = run.gathered, run.structure
    draft = Draft(run.parts, run.groups, items(s, "returned_as"), items(s, "not_parts"), run.placed, items(s, "attachments"),
                  items_info(g), g.headings, g.units_by_doc, tables=g.tables, instructions=run.instructions)
    run.repair = await repair_outline(run.asker, draft)
    take_draft(run, draft)


# ---- sorting the items by part
def _sort_one(run: Run, x: Entry, p: Rec) -> None:
    """The parts, groups or whole response one placed item or evaluation statement goes to."""
    crit, main = x.item.list == "criterion", text(p, "main")
    for k in strs(p, "places"):
        if k in run.part_items:
            (run.part_criteria if crit else run.part_items if k == main else run.also_items)[k].append(x)
        elif k in run.group_rules:
            run.group_rules[k].append(x)
        elif crit:
            run.whole_criteria.append(x)


def sort_items(run: Run) -> None:
    """Which items are answered in full in each part and which are only mentioned there, which statements score each part or the
    whole response, which are rules of a group, and the bucket each went to. An R twin goes where its G twin went, but only the
    G twin is listed in a part (twins are counted in both lists)."""
    keys = [text(p, "key") for p in run.parts]
    run.part_items, run.also_items, run.part_criteria = ({k: list[Entry]() for k in keys} for _ in range(3))
    run.group_rules = {text(g, "key"): [] for g in run.groups}
    run.whole_criteria, run.where = [], {}
    for x in run.gathered.items:
        p = run.placement(x)
        if not p:
            continue
        run.where[x.label] = bucket(strs(p, "places"), text(p, "status"), list(run.group_rules))
        if not x.twin or x.item.list != "requirement":
            _sort_one(run, x, p)
    run.still = [x.label for x in run.gathered.items if run.placement(x) is None]


def _group(run: Run, k: str) -> Rec | None:
    return next((g for g in run.groups if k in labels_of(g.get("parts"))), None)


def plan_view(run: Run, part: Rec) -> PlanView:
    # Kept for the content-outline tool; the proposal outline does not call it (docs/outline-proposal-only-spec.md).
    """What the planning step is shown of one part."""
    k = text(part, "key")
    g = _group(run, k)
    also = run.also_items[k]
    main_at = {x.label: run.main_words(x) for x in also}
    return PlanView(part, entries=run.part_items[k], also=also, main_at=main_at, criteria=run.part_criteria[k], whole=run.whole_criteria,
                    group=g, rules=run.group_rules.get(text(g, "key"), []) if g else [], returned=run.returned.get(k, []),
                    rows=rows_of(run).get(k), guidance=[(text(i, "id"), text(i, "words")) for i in run.guidance.get(k, [])])


def _plan_checks(v: PlanView, plan: Rec | None) -> list[str]:
    if not plan:
        return [NOTHING]
    own = [x.label for x in [*v.criteria, *v.entries, *v.also]]
    return check_plan(plan, own, text(v.part, "kind"), rule_labels=[x.label for x in [*v.rules, *v.whole]])


async def plan_part(run: Run, part: Rec, sem: asyncio.Semaphore) -> None:
    # Kept for the content-outline tool; the proposal outline does not call it (docs/outline-proposal-only-spec.md).
    k = text(part, "key")
    async with sem:
        v = plan_view(run, part)
        user = plan_input(v, run.gathered.headings)
        ans, raw = await run.asker.call(f"5-plan-{k}", PLAN, user, purpose=P_PLAN)
        check = _plan_checks(v, ans)
        first: list[str] = []
        if check:  # asked again once, the second answer is the one kept
            first = check
            ans, _ = await run.asker.call(f"5-plan-again-{k}", PLAN, _ask_again(user, raw, check), purpose=P_PLAN_AGAIN)
            check = _plan_checks(v, ans)
        run.plans[k] = {"plan": ans, "check": as_list(check), "first": as_list(first)}
    run.asker.show(written_event(k, ans))


async def plan_parts(run: Run, parts: Sequence[Rec]) -> None:
    # Kept for the content-outline tool; the proposal outline does not call it (docs/outline-proposal-only-spec.md).
    """Plan these parts, a few at a time, and keep the faults of each in the order of the parts. Each part is said as it is
    written, counted in the order the plans finish."""
    sem = asyncio.Semaphore(PLAN_AT_ONCE)
    done = 0

    async def one(p: Rec) -> None:
        nonlocal done
        await plan_part(run, p, sem)
        done += 1
        run.asker.say(f"Written: {text(p, 'title')} ({done} of {len(parts)})")

    await asyncio.gather(*(one(p) for p in parts))
    for p in parts:  # in the order of the parts, not of the answers
        k = text(p, "key")
        for c in strs(run.plans[k], "first"):
            run.asker.fault(f"5-plan-{k}", f"first pass: {c}")
        for c in strs(run.plans[k], "check"):
            run.asker.fault(f"5-plan-{k}", c)


# ---- the record
def add_totals(run: Run) -> None:
    for lst in LABEL:
        labs = [x.label for x in run.gathered.items if x.item.list == lst]
        n = {b: sum(1 for lab in labs if run.where.get(lab) == b) for b in BUCKETS}
        n["not_placed"] = sum(1 for lab in labs if lab in run.still)
        if sum(n.values()) != len(labs):
            raise OutlineError(f"the {lst} counts do not add up: {len(labs)} items, {n}")
        run.totals[lst] = {"total": len(labs), **n}


def _item_record(run: Run, x: Entry) -> Rec:
    """One item: where it went. An R twin carries its G twin's placement, and each names the other in "same_as"."""
    p = run.placement(x)
    return {"label": x.label, "key": x.item.key, "list": x.item.list, "text": x.item.text, "fact_ids": [*x.item.fact_ids],
            "heading": x.heading, "places": as_list(strs(p, "places")) if p else [], "main": text(p, "main") if p else "",
            "status": text(p, "status") if p else "", "reason": text(p, "reason") if p else "",
            "where": run.where.get(x.label, "not_placed"), "same_as": x.twin}


def part_record(run: Run, p: Rec) -> Rec:
    k = text(p, "key")
    g = _group(run, k)
    files = run.returned.get(k, [])
    return {"key": k, "title": text(p, "title"), **({"buyer_title": text(p, "buyer_title")} if p.get("buyer_title") else {}),
            "kind": text(p, "kind"), "proposed": p.get("proposed") is True, "limit": text(p, "limit"),
            "from": as_list(labels_of(p.get("from"))), "group": text(g, "key") if g else "", "buyer_words": text(p, "buyer_words"),
            "purpose": text(p, "purpose"), "tables": as_list(run.part_tables.get(k, [])),
            "returned_as": [text(f, "name") for f in files], "returned_purpose": [text(f, "purpose") for f in files],
            "items": [x.label for x in run.part_items[k]], "also": [x.label for x in run.also_items[k]],
            "criteria": [x.label for x in run.part_criteria[k]],
            "rules": [x.label for x in run.group_rules.get(text(g, "key"), [])] if g else [],
            **part_fields(run.planning, text(p, "title"))}  # kept by title: a part whose title changed loses them, by design


def record_of(run: Run, client: CompletionClient, view: View) -> Rec:
    """The record of a finished run. `run.answers` and `run.answered_from` are for an outline made from another by the customer's
    answer, instruction or withdrawal (`answer.py`, `edit.py`); `instructions` are every instruction the customer gave on the way to
    this outline (`instructions.py`); the "resume" part is what those steps need besides the repair's last snapshot."""
    found = run.found or {}
    st = run.structure
    repair: Json = {k: v for k, v in run.repair.items() if k not in ("counts", "before_titles", "after_titles")} if run.repair else None
    return {"version": VERSION, "about": run.about, "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "built_from": fingerprint(run.gathered, view), "model": str(getattr(client, "model", "")),
            "parts": [part_record(run, p) for p in run.parts], "groups": as_list(run.groups),
            "not_parts": items(run.structure, "not_parts"), "returned_as": items(run.structure, "returned_as"), "items": [_item_record(run, x) for x in run.gathered.items],
            "due": run.gathered.due, "totals": dict(run.totals), "questions": as_list(run.questions), "repair": repair, "faults": as_list(run.asker.faults),
            "calls": dict(run.asker.calls), "timings": as_list(run.asker.timings),
            "prescribed": {"answer": found.get("prescribed", "not found"), "parts": len(items(found, "parts")), "problems": as_list(run.found_problems),
                           "found": [{"label": lab, **q} for lab, q in prescribed_parts(run.found)]},
            "owners": owners_kept(run.planning), "answers": as_list(run.answers), "answered_from": run.answered_from, "instructions": as_list(run.instructions),
            "resume": {"attachments": items(st, "attachments"), "found_why": text(found, "why"), "structure_source": text(st, "source"),
                       "structure_why": text(st, "why"), "structure_problems": as_list(run.structure_problems),
                       "moved": as_list(run.moved), "gone": dict(run.gone)},
            "markdown": render_outline(run)}


async def drafted_run(client: CompletionClient, ledger: Ledger, view: View, *, about: str, watch: Watch = Watch(),
                      instructions: Sequence[Rec] = (), planning: Rec | None = None) -> Run:
    """The run of an outline after the check and repair stage, with its items sorted by part: every step of `make_outline` but the
    totals and the record. It is what the content-outline tool will plan from (`plan_parts`); the proposal outline goes no further."""
    g: Gathered = gather(ledger.bid, ledger, view)
    texts, names = internal_guard(ledger, g)
    run = Run(about, g, Asker(client, texts, names, watch.progress, watch.build), instructions=copy.deepcopy(list(instructions)),
              planning=copy.deepcopy(planning or {}))
    _head(run, 1)
    _say_read(run)
    _head(run, 2)
    await _find(run, view)
    _say_found(run)
    await _structure(run)
    _settle_structure(run)
    _say_parts(run)
    _head(run, 3)
    await _place(run)
    _head(run, 4)
    await _repair(run)
    sort_items(run)
    return run


async def make_outline(client: CompletionClient, ledger: Ledger, view: View, *, about: str, watch: Watch = Watch(),
                       instructions: Sequence[Rec] = (), planning: Rec | None = None) -> Rec:
    """The record of an outline of the bid's response (no `id`: the caller stores it). `watch.progress` is told each step in plain
    words, `watch.build` the outline as it is built (`building.py`).
    `instructions`: those of the outline this one is made again from (all of them, as its record keeps them); each not withdrawn
    is handed back to the repair agent (`repair.apply_again`) and the record keeps them all, with the state each is in now.
    `planning`: what the outline this one is made again from keeps for its parts and owners (`fields.planning_of`): the record gives
    each part with the same title its owner, reviewer, pages, draft due and status.

    OutlineError when an internal fact reaches a prompt, when the structure cannot be settled (asked twice), or when the counts of the
    lists do not add up. Faults of other steps are kept in the record's `faults`."""
    run = await drafted_run(client, ledger, view, about=about, watch=watch, instructions=instructions, planning=planning)
    _head(run, 5)
    add_totals(run)
    return record_of(run, client, view)
