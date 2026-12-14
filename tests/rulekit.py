"""Shared by the tests of the company rules in the chat and the approvals list: a bid whose build holds company-rule conflicts (one for
each rule, from `bid/policy.py`), and the rules they are about. No model is called."""

from __future__ import annotations

from ledger_kit import cite, fact, make_bid

from fact_extractor.bid import policy
from fact_extractor.bid.conflicts import conflict_json
from fact_extractor.bid.manifest import Bid
from fact_extractor.company import RuleBook
from fact_extractor.store import Layout

TERMS = {"r1": "Prices must hold for 120 days.", "r2": "Liability is unlimited.", "r3": "Source code goes into escrow."}
ASKS = {"r1": ("prices valid for 120 days", "prices valid for 90 days"), "r2": ("unlimited liability", "liability capped at contract value"),
        "r3": ("source code in escrow", "no source code in escrow")}  # what each term asks, and what the rule allows
RULE_ROWS = [("Price validity", "Prices are valid for 90 days.", "VP of Sales", False, True),
             ("Liability cap", "Liability is capped at the contract value.", "Legal Director", False, True),
             ("Source code escrow", "We do not place source code in escrow.", "", True, True),
             ("Weekend work", "No weekend site work in the price.", "VP of Sales", False, False)]


def add_rules(layout: Layout) -> RuleBook:
    """r1 and r4 are the VP of Sales's (r4 is switched off), r2 the Legal Director's, r3 has no exceptions."""
    book = RuleBook(layout)
    for name, words, approver, none, on in RULE_ROWS:
        book.add(name=name, words=words, approver=approver, no_exceptions=none, on=on)
    return book


def card_facts(only: tuple[str, ...] = ("r1", "r2", "r3")) -> list:
    """One buyer term for each rule in `only`."""
    return [{**fact(f"f_{r}", "C", TERMS[r], [cite(f"p{n}.1", n, TERMS[r])]), "level": 1} for n, r in enumerate(only, start=1)]


def card_conflicts(book: RuleBook, only: tuple[str, ...] = ("r1", "r2", "r3")) -> list:
    """One company-rule conflict for each rule in `only`, in the shape `conflicts.json` holds, titled "Prices valid for 120 days; our rule: ..." (see `ASKS`)."""
    stored = {"breaks": [{"facts": [f"f_{r}"], "rule": r, "asks": ASKS[r][0], "within": ASKS[r][1]} for r in only]}
    return [conflict_json(c) for c in policy.conflicts(card_facts(only), stored, book.view().rules, names={})]


def bid_with_cards(layout: Layout, name: str = "b1", *, only: tuple[str, ...] = ("r1", "r2", "r3")) -> Bid:
    """A bid with the company-rule conflicts of `only`; the rules must exist already (`add_rules`)."""
    return make_bid(layout.root, card_facts(only), card_conflicts(RuleBook(layout), only), name=name, runs=layout.root)
