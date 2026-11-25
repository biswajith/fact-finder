"""The web layer's view of one bid: its ledger (every change goes through `ledger.Ledger`) and the run the pages show.

Temporary: phase 5 replaces this module with the API layer's own state. The summaries and the chat are not here any more: they
are `summaries.SummaryService` and `chat.ChatStore`.
"""

from __future__ import annotations

from pathlib import Path

from ..bid.manifest import Bid
from ..ledger import Ledger
from .runs import Run


class Space:
    """One bid, as the pages see it."""

    def __init__(self, bid: Bid, ledger: Ledger | None = None) -> None:
        self.bid = bid
        self.ledger = ledger or Ledger(bid)

    @property
    def facts_path(self) -> Path:
        return self.bid.paths.facts

    def state(self):
        return self.ledger.state()

    def run(self) -> Run:
        """The build's facts and report as the run the pages show."""
        records = self.ledger.base()
        report = self.ledger.report()
        pages = (report or {}).get("pages") or max((c["page"] for r in records for c in r["citations"] if c["page"]), default=1)
        return Run(self.facts_path, records, report, None, self.bid.bid_id, "bid", int(pages), None)


__all__ = ["Space"]
