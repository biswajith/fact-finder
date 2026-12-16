"""The two tools only a plan has: `propose_plan` (after the lookups) and `update_plan` (while it runs).

They are offered in the same tool list every call sends, so one prefix is cached; code decides what may run when. A plan lists
its changes (the facts it will edit or delete, the conflicts it will resolve), checked here against the bid.
"""

from __future__ import annotations

from ..domain.records import Rec, rec_of, text
from ..text.templates import fill
from ..domain.types import Json
from ..text import clip_json
from .args import ProposePlanArgs, UpdatePlanArgs
from .ctx import Ctx, Proposal
from .errors import ToolError
from .guards import is_buyer, is_record, warn_once_in_conflict
from .plan import CHANGE_OPS, MAX_REPLANS, RULES_CHECK_ID, Change, Step, is_no_revision, numbered, step_id_problems, trim_step_ids, update_steps
from .planprompts import MAX_STEP_IDS, MAX_STEPS, NO_PLAN_RUNNING, POLICY_CLICK, PROPOSED_ENOUGH, RESOLVE_POLICY_IN_PLAN
from .tools_matrix import rows_of
from .tools_write import guessed_keys

MAX_FINDINGS = 2000  # characters of findings a plan keeps
MAX_ASSUMED = 400
NOT_READ = ("found is false, but no section was read whole this turn. Before the documents are said not to state it, look at the "
            "contents page for the section it would be in, read that section with search and section=<its title>, then propose "
            "the plan again (found false only if that section does not state it either).")


def _row_change(cid: str, rows: set[str]) -> Change:
    if cid not in rows:
        raise ToolError(f"no matrix row {cid}; use the row IDs get_matrix gives")
    return Change("matrix", cid)


def _check_change(cid: str) -> Change:
    if cid != RULES_CHECK_ID:
        raise ToolError(f"a rules_check change has the id {RULES_CHECK_ID}")
    return Change("rules_check", cid)


def _other_change(ctx: Ctx, op: str, cid: str, *, rows: set[str]) -> Change:
    """A listed change that is not of a fact: a matrix row, the check of the company rules, or a conflict resolved."""
    if op == "matrix":
        return _row_change(cid, rows)
    if op == "rules_check":
        return _check_change(cid)
    known = ctx.ledger.state().conflict(cid)
    if known is None:
        raise ToolError(f"no conflict {cid}; use a conflict ID a tool returned")
    if op == "resolve" and known.get("origin") == "policy":
        raise ToolError(fill(RESOLVE_POLICY_IN_PLAN, conflict_id=cid, click=POLICY_CLICK))
    return Change(op, cid)


def _change_of(ctx: Ctx, raw: Json, *, strict: bool, rows: set[str]) -> Change:
    """One listed change, checked: the fact, conflict or matrix row (one of `rows`) must exist. An edit of a fact in an
    open conflict is sent back once."""
    state = ctx.ledger.state()
    c = rec_of(raw)
    op = text(c, "op")
    cid = str(c.get("id") or c.get("fact_id") or c.get("conflict_id") or "")
    op = "edit" if op == "restore" else op
    if op not in CHANGE_OPS or not cid:
        raise ToolError("each change is {op: edit, delete, resolve, matrix or rules_check, id: the fact ID, the conflict ID, the "
                        "matrix row ID, or company-rules for rules_check}")
    if op in ("matrix", "rules_check", "resolve"):
        return _other_change(ctx, op, cid, rows=rows)
    fact = state.get(cid)
    if fact is None:
        raise ToolError(f"no fact {cid}; use only IDs from the tools")
    if op == "edit" and strict:
        warn_once_in_conflict(ctx, cid, planning=True)
    return Change(op, cid, is_record(ctx, fact), is_buyer(ctx, fact))


def plan_changes(ctx: Ctx, raw: Json, *, strict: bool = True) -> list[Change]:
    """The changes a plan lists, checked against the bid; no list means none. With `strict` off (a plan written as text), an
    entry that is wrong is left out instead of sent back."""
    if not isinstance(raw, list):
        return []
    out: list[Change] = []
    rows = set(rows_of(ctx)) if any(rec_of(c).get("op") == "matrix" for c in raw) else set()
    for c in raw:
        try:
            entry = _change_of(ctx, c, strict=strict, rows=rows)
        except ToolError as e:
            if strict:
                raise
            if ctx.tlog is not None:
                ctx.tlog.log("plan_change_dropped", change=clip_json(c), error=str(e))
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
    """The planner's closed answer that the lookups answer the message (DECISIONS 9.26); only a plan written while exploring."""
    return ctx.exploring and a.answer_only is True


def _refuse_unread(ctx: Ctx, a: ProposePlanArgs) -> None:
    """Refuse a plan that says the lookups found nothing when no section was read whole: look at the contents, read the section
    it points to, and propose again. Not in the last round before the plan, when only propose_plan runs and nothing can be read."""
    if a.found is False and not ctx.sections_read and not ctx.proposing:
        raise ToolError(NOT_READ)


def _proposed_again(ctx: Ctx) -> bool:
    """Whether this call re-proposes the running plan; a running plan that cannot be proposed again, or no plan, is refused."""
    if ctx.exploring:
        return False
    if ctx.plan is None:
        raise ToolError(NO_PLAN_RUNNING)
    if ctx.replans >= MAX_REPLANS:
        raise ToolError(PROPOSED_ENOUGH)
    return True


def _cut_note(moved: list[str], findings: str, assumed: str) -> str:
    """What the plan was cut by, so the model sees it: fact IDs moved out of steps, findings or the assumption cut short."""
    notes = []
    if moved:
        notes.append(f"A step named more than {MAX_STEP_IDS} fact IDs; the extra ones ({', '.join(moved)}) were moved out of the "
                     f"steps into the findings. Name at most {MAX_STEP_IDS} per step.")
    if len(findings) > MAX_FINDINGS:
        notes.append(f"The findings were cut to {MAX_FINDINGS} characters; keep them shorter.")
    if len(assumed) > MAX_ASSUMED:
        notes.append(f"The assumption was cut to {MAX_ASSUMED} characters; keep it to one sentence.")
    return " ".join(notes)


def _refuse_guess(ctx: Ctx, assumed: str, steps: list[str]) -> None:
    """Refuse a plan whose assumption guesses which value the customer means, and keep the keys they could mean."""
    guessed = guessed_keys(ctx, assumed, steps)
    if guessed:
        ctx.ambiguous_keys = guessed  # ask_customer must give all of them, and the safety net asks if the model writes prose instead
        raise ToolError(f"assumed: you are guessing which value the customer means ({guessed[0]}); their message does not name it. "
                        "Do not assume it: call ask_customer with kind \"value\" and every key they could mean: " + ", ".join(guessed))


async def propose_plan_tool(ctx: Ctx, a: ProposePlanArgs) -> Rec:
    # A running plan that lists its changes may be proposed again, when a change it needs was not listed.
    again = _proposed_again(ctx)
    if a.question and a.question.strip() and a.steps:
        raise ToolError("give steps or question, not both: steps to carry out, or a question to ask the customer first")
    if a.question and a.question.strip():
        ctx.proposed = Proposal(question=" ".join(a.question.split()), kind=a.kind)
        return {"ok": True, "asked": True}
    _refuse_unread(ctx, a)
    steps, moved = _checked_steps(ctx, a.steps)
    findings = (a.findings or "").strip()
    extra = [i for i in moved if i not in findings]
    if extra:
        findings = f"{findings}\nAlso relevant: {', '.join(f'[{i}]' for i in extra)}".strip()
    assumed = " ".join((a.assumed or "").split())
    _refuse_guess(ctx, assumed, steps)
    changes = plan_changes(ctx, [{"op": c.op, "id": c.id} for c in a.changes or []])
    if again:
        ctx.replans, ctx.replanned = ctx.replans + 1, True
    ctx.proposed = Proposal(steps=[" ".join(s.split()) for s in steps], findings=findings[:MAX_FINDINGS],
                            changes=changes, assumed=assumed[:MAX_ASSUMED], kind=a.kind,
                            answer_only=_answer_only(ctx, a))
    out: Rec = {"ok": True, "plan": numbered([Step(s) for s in ctx.proposed.steps])}
    note = _cut_note(moved, findings, assumed)
    if note:
        out["note"] = note
    return out


async def update_plan_tool(ctx: Ctx, a: UpdatePlanArgs) -> Rec:
    if ctx.plan is None:
        raise ToolError("there is no plan in this turn")
    if not a.done and not a.revise:
        raise ToolError("give done (the numbers of the steps now done) or revise (new steps for the ones not yet done)")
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
