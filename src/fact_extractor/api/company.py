"""The company's rules: the list, and adding, changing and deleting one. One list for every bid (`company/rules.py`). The exceptions
waiting for a role to approve, and the cards of one rule, across every bid."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from ..bid.manifest import Bid, list_bids
from ..chat.rulesread import approver_is, for_rule, waits_for_approver
from ..company import Rule, RuleBook, RuleNotFound
from ..domain.records import text
from ..ledger import NotFound
from .conflicts import conflict_view, latest_runs
from .deps import Svc, being_read
from .wire import ApprovalView, ApproverView, Ok, RuleIn, RulesView, RuleView

router = APIRouter()


def _view(rule: Rule) -> RuleView:
    return RuleView(id=rule.id, name=rule.name, words=rule.words, approver=rule.approver, no_exceptions=rule.no_exceptions,
                    on=rule.on, edited_at=rule.edited_at)


@router.get("/api/company/rules")
async def list_rules(svc: Svc) -> RulesView:
    found = RuleBook(svc.layout).view()
    return RulesView(rules=[_view(r) for r in found.rules], approvers=[ApproverView(role=a.role, rules=a.rules) for a in found.approvers],
                     changed_at=found.changed_at)


@router.post("/api/company/rules")
async def add_rule(svc: Svc, body: RuleIn) -> RuleView:
    return _view(RuleBook(svc.layout).add(name=body.name, words=body.words, approver=body.approver, no_exceptions=body.no_exceptions, on=body.on))


@router.put("/api/company/rules/{rule_id}")
async def change_rule(svc: Svc, rule_id: str, body: RuleIn) -> RuleView:
    try:
        return _view(RuleBook(svc.layout).change(rule_id, name=body.name, words=body.words, approver=body.approver,
                                                 no_exceptions=body.no_exceptions, on=body.on))
    except RuleNotFound as e:
        raise NotFound(str(e)) from e


@router.delete("/api/company/rules/{rule_id}")
async def delete_rule(svc: Svc, rule_id: str) -> Ok:
    try:
        RuleBook(svc.layout).delete(rule_id)
    except RuleNotFound as e:
        raise NotFound(str(e)) from e
    return Ok()


@router.get("/api/company/approvals")
async def approvals(svc: Svc, role: Annotated[str, Query()] = "") -> list[ApprovalView]:
    """The open company-rule conflicts, across every bid, whose rule's approver is `role` (any letter case): not answered, not asked of
    the buyer, in the bids' order. An unknown role, or none, gives an empty list; a bid being read is left out (its conflicts are not final)."""
    found: list[ApprovalView] = []
    for row in list_bids(svc.layout) if role.strip() else []:
        bid = Bid(svc.layout, str(row["bid_id"]))
        if being_read(svc, bid):
            continue
        ledger = svc.ledgers.of(bid)
        latest = latest_runs(ledger)
        found += [ApprovalView(bid_id=bid.bid_id, bid_name=text(row, "name"), conflict=conflict_view(svc, ledger, c, latest_run=latest))
                  for c in ledger.state().conflicts if waits_for_approver(c) and approver_is(c, role)]
    return found


@router.get("/api/company/rules/{rule_id}/cards")
async def rule_cards(svc: Svc, rule_id: str) -> list[ApprovalView]:
    """Every conflict card of this company rule, across every bid, in the bids' order, whatever its state (open, asked the buyer, answered);
    a bid being read is left out (its conflicts are not final). An unknown rule is a 404."""
    try:
        RuleBook(svc.layout).get(rule_id)
    except RuleNotFound as e:
        raise NotFound(str(e)) from e
    found: list[ApprovalView] = []
    for row in list_bids(svc.layout):
        bid = Bid(svc.layout, str(row["bid_id"]))
        if being_read(svc, bid):
            continue
        ledger = svc.ledgers.of(bid)
        latest = latest_runs(ledger)
        found += [ApprovalView(bid_id=bid.bid_id, bid_name=text(row, "name"), conflict=conflict_view(svc, ledger, c, latest_run=latest))
                  for c in for_rule(ledger.state().conflicts, rule_id)]
    return found
