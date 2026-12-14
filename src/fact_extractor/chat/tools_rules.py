"""`get_company_rules` in a bid's chat: the company's rules, each with this bid's company-rule conflicts for it. Read only."""

from __future__ import annotations

from ..company import RuleBook
from ..domain.records import Rec
from ..domain.types import Json
from .args import GetCompanyRulesArgs
from .ctx import Ctx
from .rulesread import answer_of, for_rule, is_open, none_note, pick_rules, rule_rec, same_role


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
    return {"rules": rows, **none_note(view, picked)}
