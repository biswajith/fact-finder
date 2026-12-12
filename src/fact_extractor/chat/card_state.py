"""Where a card's answer stands against the bid as it is now: not written, queued, running, done, failed or stale, and why. Pure: it reads
the stored result and the bid's facts and documents, and calls nothing. The card runner, the cards API, `get_overview` and `get_bid`
all use it; it lives here, below them, so each can import it."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ..bid.manifest import Bid
from ..domain.records import Rec, strs
from ..domain.types import Json
from ..ledger import Ledger
from ..summaries.answer_hash import OPEN_CONFLICTS, HashInputs, inputs_for, why_stale
from ..summaries.card_defs import CardDef
from ..summaries.card_results import CardResult

NOT_WRITTEN, QUEUED, RUNNING, DONE, FAILED, STALE = "not written", "queued", "running", "done", "failed", "stale"


def facts_by_id(ledger: Ledger) -> dict[str, Rec]:
    """Every fact of the bid as it is now, by ID (deleted ones included: the hash sees them change). A fact in an open conflict
    carries the IDs of those conflicts under `OPEN_CONFLICTS`, so the hash sees a conflict raised, settled or taken back."""
    state = ledger.state()
    open_on: dict[str, list[Json]] = {}
    for c in state.conflicts:
        if c["status"] == "open":
            for fid in strs(c, "fact_ids"):
                open_on.setdefault(fid, []).append(str(c["id"]))
    return {(i := str(f["fact_id"])): {**f, OPEN_CONFLICTS: open_on[i]} if i in open_on else f for f in state.facts}


def document_marks(bid: Bid) -> list[str]:
    """What changes when a document read for the bid does: each read document's ID with the stored result it was read to."""
    return [f"{d.doc_id}:{d.result}" for d in bid.manifest().documents if d.result]


@dataclass(frozen=True)
class Freshness:
    """Whether a stored answer is still what the bid says: `state` is not written, failed, done or stale; `why` says what moved;
    `reason` is the reason a re-run would have (facts_changed, documents_changed or prompt_edited)."""

    state: str
    why: tuple[str, ...] = ()
    reason: str = ""


def freshness(card: CardDef, result: CardResult | None, *, facts: dict[str, Rec], documents: Sequence[str]) -> Freshness:
    if result is None:
        return Freshness(NOT_WRITTEN)
    if result.error:
        return Freshness(FAILED)
    now = inputs_for(result.cited, facts, documents=documents, prompt=card.prompt)
    if now.digest() == result.hash:
        return Freshness(DONE)
    why = tuple(why_stale(result.inputs, now)) or ("what the answer was written from changed",)
    return Freshness(STALE, why, _reason(result.inputs, now))


def _reason(stored: HashInputs, now: HashInputs) -> str:
    if stored.documents != now.documents:
        return "documents_changed"
    return "prompt_edited" if stored.prompt != now.prompt else "facts_changed"
