"""The company-rules tools of a bid's chat: `get_company_rules` (the company's rules, each with this bid's company-rule conflicts for it;
read only) and `check_company_rules` (the check of the bid against them again, the one of the Conflicts page)."""

from __future__ import annotations

from ..bid.policy_check import check_again, stored_policy
from ..bid.policy import is_stale
from ..company import RuleBook
from ..domain.records import Rec, sub, text
from ..domain.types import Json
from .args import CheckCompanyRulesArgs, GetCompanyRulesArgs
from .ctx import Ctx
from .errors import ToolError
from .rulesread import answer_of, for_rule, is_open, none_note, pick_rules, rule_id_of, rule_rec, same_role


def _show(ctx: Ctx, found: list[Rec]) -> None:
    """The reply carries these conflicts as cards (`ctx.conflict_ids`), those still open and not carried already."""
    for c in found:
        if is_open(c) and str(c["id"]) not in ctx.conflict_ids:
            ctx.conflict_ids.append(str(c["id"]))


async def get_company_rules_tool(ctx: Ctx, a: GetCompanyRulesArgs) -> Rec:
    """The rules asked for, and under each the bid's conflicts about it. A call that names rules (`rule_ids`) or a role (`approver`)
    also puts this bid's open cards for them under the reply, the cards of the Conflicts page, answered by a click on the card and
    nowhere else; so does any call for the rules the customer's own role ("Acting as") approves, whatever it named."""
    view = RuleBook(ctx.ledger.bid.layout).view()
    picked = pick_rules(view, a)
    conflicts = ctx.ledger.state().conflicts
    rows: list[Json] = []
    for rule in picked:
        found = for_rule(conflicts, rule.id)
        rows.append({**rule_rec(rule), "conflicts": [answer_of(c) for c in found]})
        if a.rule_ids is not None or a.approver is not None or same_role(ctx.acting_as, rule.approver):
            _show(ctx, found)
    checked = not is_stale(stored_policy(ctx.ledger.bid), view.rules)
    return {"rules": rows, "checked_against_current_rules": checked, **none_note(view, picked)}


async def check_company_rules_tool(ctx: Ctx, a: CheckCompanyRulesArgs) -> Rec:
    """Ask the company-rules check again over the bid's facts, as the Conflicts page's "Check again" does (`bid.policy_check`). With
    no model key nothing is asked or written. The open company-rule conflicts it leaves are shown as cards under the reply."""
    client = ctx.small() if ctx.small is not None else None
    if client is None:
        raise ToolError("No model key is set, so the company rules can't be checked")
    done = await check_again(ctx.ledger.bid, client)
    found = [c for c in ctx.ledger.state().conflicts if rule_id_of(c)]
    _show(ctx, found)
    return {"asked": done.asked, "stale_before": done.stale_before, "company_rule_conflicts": len(found),
            "open": [{"conflict_id": text(c, "id"), "title": text(c, "title"), "rule": rule_id_of(c), **_who(c)} for c in found if is_open(c)]}


def _who(c: Rec) -> Rec:
    """Who approves an exception to the conflict's rule: its approver, or `no_exceptions` true when no one can."""
    rule = sub(c, "rule")
    return {"no_exceptions": True} if rule.get("no_exceptions") is True else {"approver": text(rule, "approver")}
