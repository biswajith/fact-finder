"""The company's rules: the list, and adding, changing and deleting one. One list for every bid (`company/rules.py`)."""

from __future__ import annotations

from fastapi import APIRouter

from ..company import Rule, RuleBook, RuleNotFound
from ..ledger import NotFound
from .deps import Svc
from .wire import ApproverView, Ok, RuleIn, RulesView, RuleView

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
