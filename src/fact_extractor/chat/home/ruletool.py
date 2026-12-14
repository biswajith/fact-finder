"""`get_company_rules` in the Bids-page chat: the company's rules, each with the narrative proposals that have an open conflict
about it. Read only; the rules are the bid chat's too (`chat/rulesread.py`)."""

from __future__ import annotations

from ...domain.records import Rec
from ...domain.types import Json
from ...llm import ToolSpec
from ..args import GetCompanyRulesArgs
from ..rulesread import for_rule, is_open, none_note, pick_rules, rule_rec
from ..schema import schema_of
from ..tools import parse
from .agent import HomeAgent
from .toolwords import TEXTS

COMPANY_RULES_SPEC: ToolSpec = {"type": "function", "function": {
    "name": "get_company_rules", "description": TEXTS["GET_COMPANY_RULES"], "parameters": {**schema_of(GetCompanyRulesArgs)}}}


def _open_cards(agent: HomeAgent) -> tuple[list[tuple[str, str, list[Rec]]], list[Json]]:
    """Each narrative proposal's open conflicts about company rules, and the names of those still being read."""
    found: list[tuple[str, str, list[Rec]]] = []
    reading: list[Json] = []
    for b in agent.all_bids():
        if agent.reading(b.bid_id):
            reading.append(b.name)
        else:
            found.append((b.bid_id, b.name, [c for c in agent.ledger_of(b.bid_id).state().conflicts if is_open(c)]))
    return found, reading


def get_company_rules(agent: HomeAgent, args: Rec) -> Rec:
    """The result of one call, or a `ToolError` that says which argument is wrong and what to send (the caller turns it into the result)."""
    view = agent.rules()
    picked = pick_rules(view, parse(GetCompanyRulesArgs, args))
    bids, reading = _open_cards(agent)
    rows: list[Json] = []
    for rule in picked:
        cards: list[Json] = [{"bid_id": bid_id, "bid_name": name, "conflict_id": c["id"], "title": c["title"], **({"asked_buyer": True} if c.get("asked") else {})}
                 for bid_id, name, conflicts in bids for c in for_rule(conflicts, rule.id)]
        rows.append({**rule_rec(rule), "bids": cards, **({"still_reading": reading} if reading else {})})
    return {"rules": rows, **none_note(view, picked)}
