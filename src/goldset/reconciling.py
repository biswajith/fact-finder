"""reconcile: code sends items out of attempts to a human; the planner retries, rewrites, splits or drops the rest
and adds items for the coverage units still uncovered."""

import asyncio
from collections import Counter

from . import prompts as P
from .admit import admit
from .chunks import chunk_of
from .coverage import render_units
from .deps import OPEN, Deps, Round, State
from .messages import bullets, clip, item_block, reasons, task_head
from .schemas import Item, ReconcileAction, ReconcilePlan, Task
from .sources import span_error

LIVE = ("accepted", *OPEN)


def escalate(rd: Round) -> None:
    """An item that failed its last allowed attempt goes to a human."""
    for item in rd.items.values():
        if item.status == "failed" and item.attempts >= rd.deps.cfg.loop.max_attempts:
            item.status, item.note = "needs_human", f"failed {item.attempts} attempts; last: " + "; ".join(reasons(item))[:800]


def room_for(rd: Round, task: Task) -> int:
    """New items allowed this round: up to the case target, then more while coverage is short."""
    deps = rd.deps
    if task.mode == "reference":
        return 0
    mine = rd.mine(task)
    n_open = sum(i.status in OPEN for i in mine)
    want = deps.target(task) - sum(i.status in LIVE for i in mine)
    if deps.coverage(task, rd.items).ratio < deps.cfg.coverage.target:
        want = max(want, deps.cfg.coverage.max_new_per_round - n_open)
    return max(0, min(want, deps.cap(task) - len(mine)))


def _item_line(item: Item) -> str:
    case = clip(item.candidate.case_input if item.candidate else item.instruction, 200)
    where = "aggregate" if item.aggregate else item.chunk_id
    return f"- {item.id} [{item.status}] [{where}] {item.case_type} span {item.span.key()}: {case}"


def _failed_block(item: Item) -> str:
    cand = item.candidate.model_dump_json(indent=1) if item.candidate else "(none)"
    return (f"{item_block(item)}\nspan: {item.span.key()}\nattempts: {item.attempts}\nlast candidate:\n{clip(cand, 1500)}\n"
            "problems:\n" + bullets(reasons(item)))


def reconcile_user(rd: Round, task: Task, room: int) -> str:
    """The planner's view of one task: its live and failed items, its coverage, how many items it may add."""
    deps, mine = rd.deps, rd.mine(task)
    cov = deps.coverage(task, rd.items)
    live = "\n".join(_item_line(i) for i in mine if i.status in LIVE) or "(none)"
    failed = "\n\n".join(_failed_block(i) for i in mine if i.status == "failed") or "(none)"
    kinds = ", ".join(f"{k} {a}/{b}" for k, (a, b) in sorted(cov.by_kind.items()))
    return (f"{task_head(deps, task)}\n\nMODE: {task.mode}\n\n{deps.overview(task)}\n\n"
            f"ACCEPTED AND OPEN ITEMS:\n{live}\n\nFAILED ITEMS:\n{failed}"
            f"\n\nCOVERAGE: {cov.covered}/{cov.total} units ({cov.ratio:.0%}; target {deps.cfg.coverage.target:.0%}): {kinds}. "
            f"{sum(i.status == 'accepted' for i in mine)} accepted, target {deps.target(task)} cases.\n"
            f"UNCOVERED UNITS (rarest first)\n{render_units(cov.uncovered, deps.cfg.coverage.max_listed)}\n\n"
            f"You may add at most {room} new item(s).")


async def ask(rd: Round, task: Task) -> ReconcilePlan | None:
    """Ask the planner what to do with a task's failed items and coverage gaps (None: nothing to decide)."""
    room = room_for(rd, task)
    if room == 0 and not any(i.status == "failed" for i in rd.mine(task)):
        return None
    user = reconcile_user(rd, task, room)
    return await rd.deps.brain.structured("reconcile", ReconcilePlan, system=P.RECONCILER.format(room=room), user=user)


def _retry(item: Item, feedback: str) -> None:
    item.feedback.append(feedback or "; ".join(reasons(item)))
    item.status = "pending"


def _rewrite(rd: Round, item: Item, action: ReconcileAction) -> None:
    """Replace the item's spec with the planner's and start it over."""
    source, new = rd.deps.sources[rd.task_of(item).source_id], action.replacement
    assert new is not None
    item.span, item.case_type, item.instruction, item.acceptance = new.span(), new.case_type, new.instruction, new.acceptance[:5]
    item.aggregate = new.aggregate and source.kind == "json"
    item.chunk_id = None if item.aggregate else chunk_of(rd.deps.atlas[source.id].chunks, item.span)
    item.feedback = [action.feedback] if action.feedback else []
    item.candidate, item.blind, item.status = None, None, "pending"


def _split(rd: Round, item: Item, action: ReconcileAction) -> None:
    kids = admit(rd, rd.task_of(item), action.split_into, parent=item.id)
    item.status, item.note = "dropped", f"split into {', '.join(kids) or 'nothing (cap)'}"


def _act(rd: Round, item: Item, action: ReconcileAction) -> None:
    """Carry out one of the planner's actions on a failed item; anything it cannot do becomes a retry."""
    source = rd.deps.sources[rd.task_of(item).source_id]
    if action.action == "drop":
        item.status, item.note = "dropped", action.feedback
    elif action.action == "split" and action.split_into:
        _split(rd, item, action)
    elif action.action == "rewrite" and action.replacement is not None and span_error(source, action.replacement.span()) is None:
        _rewrite(rd, item, action)
    else:
        _retry(item, action.feedback)


def _actionable(rd: Round, task: Task, action: ReconcileAction, *, acted: set[str]) -> Item | None:
    item = rd.items.get(action.item_id)
    if item is None or item.status != "failed" or item.task_id != task.id or action.item_id in acted:
        return None
    return item


def apply_plan(rd: Round, task: Task, plan: ReconcilePlan) -> None:
    failed = [i for i in rd.mine(task) if i.status == "failed"]
    room = room_for(rd, task)
    acted: set[str] = set()
    for action in plan.actions:
        if (item := _actionable(rd, task, action, acted=acted)) is not None:
            acted.add(action.item_id)
            _act(rd, item, action)
    for item in failed:  # code fallback: the planner skipped it
        if item.id not in acted:
            _retry(item, "")
    if plan.new_items and room:
        admit(rd, task, plan.new_items, limit=room)


def _log_round(rd: Round) -> None:
    status = Counter(i.status for i in rd.items.values())
    cov = ", ".join(f"{t.id} {rd.deps.coverage(t, rd.items).ratio:.0%}" for t in rd.tasks.values())
    rd.deps.log(f"round {rd.rnd}: reconcile -> " + ", ".join(f"{k} {v}" for k, v in sorted(status.items())) + f"; coverage {cov}")


async def reconcile(deps: Deps, state: State) -> dict[str, object]:
    rd = Round.of(deps, state)
    escalate(rd)
    if rd.rnd < deps.cfg.loop.max_rounds:
        order = list(rd.tasks.values())
        plans = await asyncio.gather(*(ask(rd, t) for t in order))
        for task, plan in zip(order, plans):  # applied in task order, so item ids are the same on every re-run
            if plan is not None:
                apply_plan(rd, task, plan)
        _log_round(rd)
    deps.store.write_json(f"rounds/round_{rd.rnd:02d}.json", {"tasks": rd.tasks, "items": rd.items})
    return rd.result()
