"""The two tools only a plan has: `propose_plan` (after the lookups) and `update_plan` (while it runs).

They are offered in the same tool list every call sends, so one prefix is cached; code decides what may run when. A plan lists
its changes (the facts it will edit or delete, the conflicts it will resolve), checked here against the bid.
"""

from __future__ import annotations

from ..domain.records import Rec, rec_of, text
from ..domain.types import Json
from .args import ProposePlanArgs, UpdatePlanArgs
from .ctx import Ctx, Proposal
from .errors import ToolError
from .guards import is_record, warn_once_in_conflict
from .plan import CHANGE_OPS, MAX_REPLANS, Change, Step, is_no_revision, numbered, step_id_problems, trim_step_ids, update_steps
from .planprompts import MAX_STEPS
from .tools_matrix import rows_of

NO_CHANGES = ("give changes: the facts the plan will edit or delete, the conflicts it will resolve and the matrix rows it "
              "will change, each as {op, id}; an empty list when the plan changes nothing")


def _row_change(cid: str, rows: set[str]) -> Change:
    if cid not in rows:
        raise ToolError(f"no matrix row {cid}; use the row IDs get_matrix gives")
    return Change("matrix", cid)


def _change_of(ctx: Ctx, raw: Json, *, strict: bool, rows: set[str]) -> Change:
    """One listed change, checked: the fact, conflict or matrix row (one of `rows`) must exist. An edit of a fact in an
    open conflict is sent back once."""
    state = ctx.ledger.state()
    c = rec_of(raw)
    op = text(c, "op")
    cid = str(c.get("id") or c.get("fact_id") or c.get("conflict_id") or "")
    op = "edit" if op == "restore" else op
    if op not in CHANGE_OPS or not cid:
        raise ToolError("each change is {op: edit, delete, resolve or matrix, id: the fact ID, the conflict ID or the "
                        "matrix row ID}")
    if op == "matrix":
        return _row_change(cid, rows)
    if op == "resolve":
        if state.conflict(cid) is None:
            raise ToolError(f"no conflict {cid}; use a conflict ID a tool returned")
        return Change(op, cid)
    fact = state.get(cid)
    if fact is None:
        raise ToolError(f"no fact {cid}; use only IDs from the tools")
    if op == "edit" and strict:
        warn_once_in_conflict(ctx, cid)
    return Change(op, cid, is_record(ctx, fact))


def plan_changes(ctx: Ctx, raw: Json, *, strict: bool = True) -> list[Change]:
    """The changes a plan lists, checked against the bid. With `strict` off (a plan written as text), an entry that is wrong is
    left out instead of sent back."""
    if not isinstance(raw, list):
        if strict:
            raise ToolError(NO_CHANGES)
        return []
    out: list[Change] = []
    rows = set(rows_of(ctx)) if any(rec_of(c).get("op") == "matrix" for c in raw) else set()
    for c in raw:
        try:
            entry = _change_of(ctx, c, strict=strict, rows=rows)
        except ToolError:
            if strict:
                raise
            continue
        if entry not in out:
            out.append(entry)
    return out


def _checked_steps(ctx: Ctx, steps: list[str] | None) -> tuple[list[str], list[str]]:
    """The steps of a proposed plan, once they are known to be well formed and to name only IDs the tools returned, and
    the fact IDs taken out of steps that named too many (for the findings)."""
    if not steps or not all(s.strip() for s in steps):
        raise ToolError("give steps (a list of step texts), or a question instead of steps")
    if len(steps) > MAX_STEPS:
        raise ToolError(f"use at most {MAX_STEPS} steps")
    steps, moved = trim_step_ids(steps)
    state = ctx.ledger.state()
    problems = step_id_problems(steps, {text(f, "fact_id") for f in state.visible()}, {text(c, "id") for c in state.conflicts})
    if problems:
        raise ToolError("; ".join(problems))
    return steps, moved


def _answer_only(ctx: Ctx, a: ProposePlanArgs) -> bool:
    """The planner's closed answer that the lookups answer the message (DECISIONS 9.33); only a plan written while exploring."""
    return ctx.exploring and a.answer_only is True


async def propose_plan_tool(ctx: Ctx, a: ProposePlanArgs) -> Rec:
    # A running plan that lists its changes may be proposed again, when a change it needs was not listed.
    again = not ctx.exploring and ctx.plan is not None and ctx.replans < MAX_REPLANS
    if not ctx.exploring and not again:
        raise ToolError("there is a plan already; use update_plan to mark steps done or revise them")
    if a.question and a.question.strip() and not a.steps:
        ctx.proposed = Proposal(question=" ".join(a.question.split()))
        return {"ok": True, "asked": True}
    steps, moved = _checked_steps(ctx, a.steps)
    findings = (a.findings or "").strip()
    extra = [i for i in moved if i not in findings]
    if extra:
        findings = f"{findings}\nAlso relevant: {', '.join(f'[{i}]' for i in extra)}".strip()
    listed: Json = None if a.changes is None else [{"op": c.op, "id": c.id} for c in a.changes]
    changes = plan_changes(ctx, listed)
    if again:
        ctx.replans, ctx.replanned = ctx.replans + 1, True
    ctx.proposed = Proposal(steps=[" ".join(s.split()) for s in steps], findings=findings[:2000],
                            changes=changes, assumed=" ".join((a.assumed or "").split())[:400],
                            answer_only=_answer_only(ctx, a))
    return {"ok": True, "plan": numbered([Step(s) for s in ctx.proposed.steps])}


async def update_plan_tool(ctx: Ctx, a: UpdatePlanArgs) -> Rec:
    if ctx.plan is None:
        raise ToolError("there is no plan in this turn")
    revise = None if is_no_revision(ctx.plan, a.done, a.revise) else a.revise
    if revise and ctx.tools_run == 0:
        # A revision must come from something a tool found, not from rewording the plan the customer saw.
        raise ToolError("revise only after a tool result shows a step is wrong; start with step 1 as written")
    try:
        update_steps(ctx.plan, a.done, revise)
    except ValueError as e:
        raise ToolError(str(e)) from e
    left = [i for i, s in enumerate(ctx.plan, start=1) if not s.done]
    return {"ok": True, "plan": numbered(ctx.plan), "steps_left": [*left]}
