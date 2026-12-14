"""Shared by the Bids-page chat tests: two or three small bids in one runs folder, a `HomeAgent` over them, and a scripted model.
No model is called."""

from __future__ import annotations

from pathlib import Path

from chatkit import call
from ledger_kit import cite, fact, make_bid

from fact_extractor.bid.manifest import Bid
from fact_extractor.company import RuleBook
from fact_extractor.chat.home import HomeAgent, HomeBid, HomeStore
from fact_extractor.domain.records import Rec
from fact_extractor.ledger import Ledger
from fact_extractor.settings import Settings
from fact_extractor.store import Layout
from fact_extractor.chat.holder import ModelHolder
from fact_extractor.llm import Scripted

QUIET = Settings(compose_effort=None, chat_breakdown=False)  # no compose effort, no breakdown call: fewer scripted calls


def keyed(fid: str, key: str, value: str, text: str, level: int = 1) -> Rec:
    return {**fact(fid, "D", text, [cite(fid, 1, text)]), "key": key, "value": value, "level": level, "doc_id": "doc"}


ALPHA = [fact("f_a1", "B", "Alpha County is the buyer", [cite("p1.1", 1, "Alpha County seeks bids.")]),
         keyed("f_a2", "proposal.due", "2027-03-03", "Alpha proposals are due March 3 2027"),
         fact("f_a3", "R", "Vendor keeps alpha 24/7 support", [cite("p3.1", 3, "Vendor shall give support.")])]
BETA = [fact("f_b1", "B", "Beta City is the buyer", [cite("q1.1", 1, "Beta City seeks bids.")]),
        keyed("f_b2", "proposal.due", "2027-05-10", "Beta proposals are due May 10 2027"),
        fact("f_b3", "R", "Vendor holds beta insurance", [cite("q3.1", 3, "Vendor shall hold insurance.")])]


class Home:
    """Bids in one runs folder, and the agent over them."""

    def __init__(self, tmp_path: Path, model: Scripted, bids: dict[str, tuple[list[Rec], Rec]]) -> None:
        self.layout = Layout(tmp_path / "runs")
        self.rows: list[HomeBid] = []
        self.reading_ids: set[str] = set()
        for name, (facts, extra) in bids.items():
            bid = make_bid(tmp_path, facts, name=name)
            m = bid.manifest()
            m.customer, m.due = str(extra.get("customer", "")), extra.get("due")  # type: ignore[assignment]
            bid.save(m)
            self.rows.append(HomeBid(bid.bid_id, name, m.customer, int(extra.get("documents", 1)), len(facts)))
        self.model = model
        self.agent = HomeAgent(HomeStore(self.layout), model, self.ledger_of, lambda _id: ModelHolder(Scripted()),
                               lambda i: i in self.reading_ids, lambda: list(self.rows), RuleBook(self.layout).view, settings=QUIET)

    def ledger_of(self, bid_id: str) -> Ledger:
        return Ledger(Bid(self.layout, bid_id))


def two_bids(tmp_path: Path, model: Scripted) -> Home:
    return Home(tmp_path, model, {"Alpha": (ALPHA, {"customer": "Alpha County", "due": "2027-03-03"}),
                                  "Beta": (BETA, {"customer": "Beta City", "due": "2027-05-10"})})


def lookup(findings: str, *, query: str = "due") -> list[list[object]]:
    """The three model calls one bid's lookups take: a search, an answer with no plan, and the plan written as JSON."""
    return [[call("search", query=query)], ["Looked."], ['{"steps": ["Answer"], "findings": "' + findings + '"}']]
