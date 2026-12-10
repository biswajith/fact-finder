"""What the assistant offers to add or show on a planned Overview, derived from the bid as it is (docs/DECISIONS.md 10.11).

Two kinds, all in code, never by a model:
- a card for a kind of document read (what the buyer told us, competitors, what changed, forms): offered when a document of one of
  its types was read and gave facts for it (`RULES`; the cards' prompts are `prompts/cards/<kind>.md`, kind `suggested`);
- a card left off after the first batch (`planner.settle`) whose answer now cites a fact.

Accepting one adds the card (or shows it) without locking the role. Nothing is stored here but the reader's declines (`arrangement.py`).
"""

from __future__ import annotations

from dataclasses import dataclass

from ..bid.manifest import Bid
from ..domain.records import Rec, strs, text
from ..domain.types import Json
from ..ledger import BadRequest, Ledger
from . import arrangement, card_defs, card_results
from . import layout as L
from . import widgets as w


@dataclass(frozen=True)
class DocRule:
    """When a kind of document read offers its card: a document of one of `playbooks` was read and `codes` (any category when empty)
    gave facts."""

    kind: str  # the suggested card's ID
    codes: tuple[str, ...]
    playbooks: tuple[str, ...]
    seen: str  # what was read, for the suggestion's text


RULES: tuple[DocRule, ...] = (
    DocRule("buyer_told", ("PRIORITY", "DECIDER", "BUDGET"), ("call-transcript", "deal-notes"), "a call transcript or our deal notes"),
    DocRule("competitors", ("COMPETITOR", "ACTION"), ("deal-notes",), "our deal notes"),
    DocRule("changed", (), ("change-addendum", "reissued-rfp"), "an addendum or a reissued RFP"),
    DocRule("forms", ("S", "R"), ("fill-in-template",), "a form to fill in"),
)


def _scope(rule: DocRule) -> Rec:
    codes: list[Json] = [*rule.codes]
    kinds: list[Json] = [*rule.playbooks]
    return w.scope_of({"codes": codes, "playbooks": kinds})


def _present(bid: Bid, rule: DocRule) -> bool:
    return any(d.result and d.playbook.split("@")[0] in rule.playbooks for d in bid.manifest().documents)


def _held(bid: Bid) -> set[str]:
    """The IDs of every card the bid has."""
    return {c.id for c in card_results.cards_of(bid)}


def _document_suggestions(ledger: Ledger, held: set[str]) -> list[Rec]:
    facts = ledger.state().facts
    out: list[Rec] = []
    for rule in RULES:
        found = len(w.select(_scope(rule), facts))
        if rule.kind not in held and found and _present(ledger.bid, rule):
            title = _shipped(rule.kind).title
            out.append({"id": f"add:{rule.kind}", "kind": "add", "key": rule.kind, "title": title,
                        "text": f"{title}: {rule.seen} was read ({found} facts)"})
    return out


def _show_suggestions(bid: Bid, plan: Rec) -> list[Rec]:
    """A card left off that now holds something: its answer cites facts."""
    results = card_results.read_all(bid)
    hidden = set(strs(L.read(bid.paths, w.card_ids(bid)), "hidden"))
    out: list[Rec] = []
    for key in strs(plan, "left_off"):
        got = results.get(key)
        if key in hidden and got is not None and not got.error and got.cited:
            title = _shipped(key).title
            out.append({"id": f"show:{key}", "kind": "show", "key": key, "title": title,
                        "text": f"{title} was left off, but its answer now cites {len(got.cited)} facts"})
    return out


def _shipped(card_id: str) -> card_defs.CardDef:
    card = card_defs.shipped(card_id)
    if card is None:
        raise BadRequest(f"{card_id!r} is not a shipped card")
    return card


def suggestions(ledger: Ledger) -> list[Rec]:
    """What the assistant would add or show now, not the ones the reader declined. Nothing for a bid the assistant did not lay out."""
    bid = ledger.bid
    plan = arrangement.read(bid)
    if plan is None:
        return []
    held, declined = _held(bid), set(strs(plan, "declined"))
    found = [*_show_suggestions(bid, plan), *_document_suggestions(ledger, held)]
    return [s for s in found if text(s, "id") not in declined]


def card_spec(bid: Bid, key: str) -> tuple[str, str]:
    """The title and prompt of the card an `add` suggestion with this key makes: a shipped suggested card's."""
    shipped = card_defs.shipped(key)
    if shipped is None or shipped.kind != "suggested":
        raise BadRequest(f"no suggested card {key!r}")
    return shipped.title, shipped.prompt
