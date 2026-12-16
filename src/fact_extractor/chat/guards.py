"""What refuses a tool call before or while it runs. Each guard is a rule that was added after the model got it wrong:

- before the plan is written nothing can be changed, and in the last round before it only `propose_plan` and `ask_customer` work
  (`ask_customer` ends the turn with a card: it replaces the plan when the customer must choose between values or facts);
- while a plan runs, only the facts, conflicts and matrix rows it lists can be changed (a plan's own text did not stop the model editing
  more than it said);
- an edit to a fact that sits in an open conflict is sent back once, pointing to `resolve_conflict` (the agent edited and left
  the conflict open);
- an edit whose text drops more figures than it adds is refused unless the customer's correction removes them;
- an answer that ends a plan while changes it lists were never made is sent back once (`unmade`, used by the loop): the
  model told the customer matrix rows were confirmed when no tool had confirmed them (eval case matrix-confirm, 2026-12-02).

A guard on a tool call raises `ToolError`; its message is the tool's result, so the model reads what to do instead.
"""

from __future__ import annotations

from collections.abc import Sequence

from ..domain.records import Rec, strs, sub, text
from ..text import missing_values
from ..text.templates import fill
from .ctx import Ctx
from .errors import ToolError
from .plan import MAX_REPLANS, RULES_CHECK_ID
from .planprompts import ASK_RULE_OR_OWN, EXPLORE_REFUSED, IN_CONFLICT, IN_CONFLICT_PLANNING, LAST_ROUND, NOT_IN_PLAN, NOT_IN_PLAN_FINAL
from .points import doc_no
from .search import documents_of

RULES_CHECK_NOT_LISTED = ("check_company_rules makes model calls, and the plan does not list it. Propose the plan again with a change "
                          "{op: rules_check, id: company-rules}; it waits for the customer's yes.")
GUARDED = {"edit_fact": "fact_id", "delete_fact": "fact_id", "restore_fact": "fact_id", "resolve_conflict": "conflict_id"}
MATRIX_TOOLS = ("place_matrix_rows", "answer_matrix_rows", "exclude_matrix_rows")  # each names its rows in row_ids
RECORD_PLAYBOOKS = ("call-transcript", "deal-notes")  # what someone said, wrote or decided stays true as a record


def is_record(ctx: Ctx, fact: Rec) -> bool:
    """Whether a fact records what someone said, wrote or decided: it comes from a call or from our notes."""
    doc = documents_of(ctx.ledger).get(doc_no(fact))
    playbook = ((doc.playbook if doc else "") or text(fact, "playbook")).split("@")[0]
    return playbook in RECORD_PLAYBOOKS


def is_buyer(ctx: Ctx, fact: Rec) -> bool:
    """Whether a fact is the buyer's own text: it comes from a buyer document, not from a call or from our notes (`points.source_label`)."""
    doc = documents_of(ctx.ledger).get(doc_no(fact))
    playbook = ((doc.playbook if doc else "") or text(fact, "playbook")).split("@")[0]
    return bool(playbook) and playbook not in RECORD_PLAYBOOKS


def open_conflict(ctx: Ctx, fact_id: str, *, origin: str | None = None) -> Rec | None:
    """The first open conflict that holds the fact (of this origin, when given)."""
    return next((c for c in ctx.ledger.state().conflicts if c.get("status") == "open" and fact_id in strs(c, "fact_ids")
                 and (origin is None or c.get("origin") == origin)), None)


def refuse_policy_subject(ctx: Ctx, target: str, fact_ids: Sequence[str], *, kind: str) -> None:
    """Refuse every change to a value (`kind` "value", `target` its key, `fact_ids` the facts that state it) or a fact (`kind` "fact")
    that is the subject of an open company-rule conflict, until the customer has picked the bid's own on the card the app asks with.
    "Change the rule to X" may mean our company rule, which only the Company rules page changes, or the bid's own value or fact; a wrong
    guess rewrites the bid, and a refusal the model can answer by rewording its reason is no guard. The target is kept in `ctx.rule_asks`
    for the card (`turn._ask_card`); the pick is kept in `ctx.own_picked`."""
    if target in ctx.own_picked:
        return
    conflict = next((c for f in fact_ids if (c := open_conflict(ctx, f, origin="policy")) is not None), None)
    if conflict is None:
        return
    ctx.rule_asks.setdefault(target, str(conflict["id"]))
    rule = sub(conflict, "rule")
    raise ToolError(fill(ASK_RULE_OR_OWN, thing=f"The {kind} {target}", conflict_id=str(conflict["id"]), title=text(conflict, "title")[:120],
                         rule=text(rule, "name") or text(rule, "id"), own=kind))


def warn_once_in_conflict(ctx: Ctx, fact_id: str, *, planning: bool = False) -> None:
    """Refuse, once per fact and turn, to edit a fact that sits in an open conflict: a customer who chose a side means
    resolve_conflict, and a model that edits the fact instead leaves the conflict open (seen live 2026-11-25). While planning
    nothing can be changed, so the plan is told to list the resolve as a change instead (live 2026-12-05). A company-rule conflict
    is not once: it is `refuse_policy_subject`, every time."""
    refuse_policy_subject(ctx, fact_id, [fact_id], kind="fact")
    conflict = open_conflict(ctx, fact_id)
    if conflict is not None and conflict.get("origin") != "policy" and fact_id not in ctx.conflict_warned:
        ctx.conflict_warned.add(fact_id)
        said = IN_CONFLICT_PLANNING if planning else IN_CONFLICT
        raise ToolError(fill(said, fact_id=fact_id, conflict_id=str(conflict["id"]), title=text(conflict, "title")[:120]))


def check_phase(ctx: Ctx, name: str, changes: bool) -> None:
    """Before the plan is written nothing can be changed; in the last round before it only propose_plan runs."""
    if ctx.exploring and changes:
        raise ToolError(EXPLORE_REFUSED)
    if ctx.proposing and name not in ("propose_plan", "ask_customer"):  # asking the customer ends the turn: it is the other way out
        raise ToolError(LAST_ROUND)


def not_listed(ctx: Ctx) -> str:
    """The refusal of a change the plan does not list: propose the plan again only while that is still allowed."""
    return NOT_IN_PLAN if ctx.replans < MAX_REPLANS else NOT_IN_PLAN_FINAL


def check_listed(ctx: Ctx, name: str, args: Rec) -> None:
    """While a plan that lists its changes runs, only the facts, conflicts and matrix rows it lists can be changed; and an edit to a fact in
    an open conflict is sent back once, in case the customer was choosing a side."""
    if ctx.plan is None:
        return
    if name in MATRIX_TOOLS:
        check_rows_listed(ctx, args)
    if name == "check_company_rules" and RULES_CHECK_ID not in ctx.plan_changes:
        raise ToolError(RULES_CHECK_NOT_LISTED)
    if name not in GUARDED:
        return
    target = str(args.get(GUARDED[name], ""))
    state = ctx.ledger.state()
    known = state.conflict(target) if name == "resolve_conflict" else state.get(target)
    if known is None:
        return  # the tool reports an ID it does not know
    if target not in ctx.plan_changes:
        raise ToolError(fill(not_listed(ctx), id=target))
    if name == "edit_fact" and "text" in args:
        warn_once_in_conflict(ctx, target)


def check_rows_listed(ctx: Ctx, args: Rec) -> None:
    """A matrix tool changes only the rows the plan lists; a call that names one more changes none."""
    rows = args.get("row_ids")
    left = [r for r in rows if isinstance(r, str) and r not in ctx.plan_changes] if isinstance(rows, list) else []
    if left:
        raise ToolError(fill(not_listed(ctx), id=left[0]))


def check_figures_kept(current: str, new: str) -> None:
    """An edit must not lose an amount, date or other figure by accident. A correction that replaces a figure drops one and
    adds one; an edit that drops more figures than it adds loses information."""
    dropped = missing_values(current, [new])
    added = missing_values(new, [current])
    if len(dropped) > len(added):
        raise ToolError(
            f"the new text drops values the fact states: {', '.join(sorted(dropped))}. Keep them, or, only if the "
            "customer's correction replaces or removes them, call again with values_removed: true. If the "
            "customer gave new information rather than a correction, use add_fact instead.")


def own_entries(ctx: Ctx) -> list[Rec]:
    """The entries this turn wrote: after the turn began, written by a tool (source chat), and carrying the run tag of the ledger
    the turn writes through (none for the chat, the run's ID for a conflict-decision run). The page, a conflict run beside a
    chat turn, or the chat beside a run, are not this turn's."""
    run = ctx.ledger.run_tag
    return [e for e in ctx.ledger.log()[ctx.log_start:] if text(e, "source") == "chat" and text(e, "run") == run]


def made_ids(ctx: Ctx) -> set[str]:
    """The facts, conflicts and matrix rows the correction log entries of this turn change. An undo (restore writes them)
    changes what its target changed."""
    by_id = {text(e, "id"): e for e in ctx.ledger.log()}
    out: set[str] = set()
    for e in own_entries(ctx):
        entry = by_id.get(text(e, "target"), {}) if e.get("op") == "undo" else e
        out.update(x for x in (text(entry, "fact_id"), text(entry, "conflict_id"), text(sub(entry, "fields"), "key")) if x)
    return out


def unmade(ctx: Ctx) -> list[str]:
    """The IDs the running plan lists as changed that no entry of this turn changed, sorted; [] with no listed changes."""
    if ctx.plan is None or not ctx.plan_changes:
        return []
    return sorted(ctx.plan_changes - made_ids(ctx) - {RULES_CHECK_ID})  # the check writes no entry of the log


def check_offered(ctx: Ctx, name: str) -> None:
    """A headless turn runs only the tools it offers (`ctx.offered`; the chat's is None and offers every tool): a call to any other,
    one that exists or not, is refused with the list of those that work, so the model does not try a third."""
    if ctx.offered is not None and name not in ctx.offered:
        raise ToolError(f"{name} is not offered in this turn. The tools offered are: {', '.join(sorted(ctx.offered))}. "
                        "Use only those.")
