"""The company's rules as the chat reads them (`get_company_rules`, in the bid chat and the Bids-page chat): which rules a call
asks for, refused with the names that exist when it asks for one that does not, and the company-rule conflicts of a bid
(origin `policy`) that belong to a rule. Read only: no tool writes a rule."""

from __future__ import annotations

from collections.abc import Iterable

from ..company import Rule, RulesView
from ..domain.records import Rec, sub, text
from .args import GetCompanyRulesArgs
from .errors import ToolError


def _norm(role: str) -> str:
    return " ".join(role.split()).casefold()


def rule_rec(r: Rule) -> Rec:
    out: Rec = {"id": r.id, "name": r.name, "words": r.words, "on": r.on}
    if r.no_exceptions:
        out["no_exceptions"] = True
    else:
        out["approver"] = r.approver
    return out


def _named(view: RulesView, ids: list[str]) -> list[Rule]:
    by_id = {r.id: r for r in view.rules}
    unknown = [i for i in dict.fromkeys(ids) if i not in by_id]
    if unknown:
        have = ", ".join(by_id) or "none: no company rules are set"
        raise ToolError(f"no company rule {', '.join(unknown)}; the rule IDs are: {have}")
    return [by_id[i] for i in dict.fromkeys(ids)]


def _approved_by(view: RulesView, rules: list[Rule], role: str) -> list[Rule]:
    roles = [a.role for a in view.approvers]
    if _norm(role) not in {_norm(r) for r in roles}:
        raise ToolError(f"no company rule has the approver {role.strip()}; the roles are: {', '.join(roles) or 'none: no rule has an approver'}")
    return [r for r in rules if _norm(r.approver) == _norm(role)]


def pick_rules(view: RulesView, a: GetCompanyRulesArgs) -> list[Rule]:
    """The rules the call asks for. `rule_ids` names rules whatever their switch; without it the switched-off ones are left out
    unless `include_off`. An unknown ID or an approver no rule uses is a `ToolError` that lists the ones there are."""
    rules = _named(view, a.rule_ids) if a.rule_ids is not None else [r for r in view.rules if r.on or a.include_off]
    return _approved_by(view, rules, a.approver) if a.approver is not None else rules


def none_note(view: RulesView, picked: list[Rule]) -> Rec:
    """`{"note": ...}` saying why no rule came back, or nothing when some did."""
    if picked:
        return {}
    return {"note": ("no company rules are set; they are added on the Company rules page" if not view.rules
                     else "no rule matches; switched-off rules are left out unless include_off is true")}


def rule_id_of(c: Rec) -> str:
    """The company rule a conflict is about (its `rule`, as the build made it); "" for a conflict of any other origin."""
    return text(sub(c, "rule"), "id") if c.get("origin") == "policy" else ""


def for_rule(conflicts: Iterable[Rec], rule_id: str) -> list[Rec]:
    return [c for c in conflicts if rule_id_of(c) == rule_id]


def is_open(c: Rec) -> bool:
    return c.get("status") == "open"


def waits_for_approver(c: Rec) -> bool:
    """An open company-rule conflict nobody has asked the buyer about, whose rule has an approver: someone has to answer it."""
    rule = sub(c, "rule")
    return is_open(c) and not c.get("asked") and bool(text(rule, "approver")) and rule.get("no_exceptions") is not True


def answer_of(c: Rec) -> Rec:
    """How a company-rule conflict stands: open, answered (label, who by, when) or open with the buyer asked."""
    done = sub(c, "resolution")
    state: Rec = {"conflict_id": text(c, "id"), "title": text(c, "title"), "status": text(c, "status")}
    if done:
        state["answer"] = {"label": text(done, "label"), "who": text(done, "acting_as") or "no role named", "when": text(done, "at")}
    if c.get("asked"):
        state["asked_buyer"] = True
    return state


def same_role(a: str, b: str) -> bool:
    """Whether two spellings name one role: any letter case and spacing; never for an empty one."""
    return bool(_norm(a)) and _norm(a) == _norm(b)


def approver_is(c: Rec, role: str) -> bool:
    """Whether the role (any letter case) is the approver of the conflict's rule."""
    return _norm(text(sub(c, "rule"), "approver")) == _norm(role)
