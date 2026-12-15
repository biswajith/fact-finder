"""Reading a bid's documents: the one way the web's job, `fact-extractor bid run` and scripts/rebuild_bid.py do it. Every
ready document is read with its pictures (DECISIONS 1.15) and the purposes of its blocks (9.42), RELATE is asked again where
needed, the bid is built, then what a later document changed is applied (7.5) and, after a new bid's first read, the
Overview is laid out (10.14). No card is written here (10.15)."""

from __future__ import annotations

import dataclasses
import logging

from ..bid import process as BP
from ..bid.manifest import Bid
from ..extract.pictures import PictureReader
from ..ledger.brief import open_briefs
from ..ledger import Ledger
from ..llm import CallLog, DecisionsClient
from ..matrix import MatrixService
from ..store import ResultStore
from ..summaries.planner import plan_overview
from .services import Models

log = logging.getLogger(__name__)


def lay_out(bid: Bid) -> None:
    """Lay a new bid's Overview out (`plan_overview`); a failure is logged and the standard Overview stays."""
    try:
        plan_overview(bid)
    except Exception:
        log.exception("laying out the Overview of %s failed; the standard Overview stays", bid.bid_id)


async def read_bid(bid: Bid, ledger: Ledger, models: Models, *, opts: BP.Options, decisions: DecisionsClient | None) -> tuple[int, list[str]]:
    """Read every confirmed document not read yet and build the bid. Returns the number of facts and the failures.
    `opts` says what the caller chooses (the model, the votes, the step listener, the trial options); the call log, the pictures,
    the purposes of the blocks and what follows the build are set here."""
    calls = CallLog()
    first_read = not any(d.result for d in bid.manifest().documents)  # a new bid: the Overview is laid out after its first read
    store = ResultStore(bid.layout)

    async def after_build() -> None:
        ledger.apply_documents()  # before any card is written, so cards see what a later document changed
        if first_read:
            lay_out(bid)

    client = models.pictures(opts.model, calls)
    full = dataclasses.replace(opts, log=calls, after_build=after_build, briefs=lambda: open_briefs(ledger), purposes=MatrixService(models.completion(calls)).roles,
                               pictures=PictureReader(client, store.layout) if client is not None else None)
    return await BP.Reader(bid, models.reader(opts.model), store, opts=full).run(decisions)
