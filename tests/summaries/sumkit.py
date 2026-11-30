"""Shared by the summary tests: a ledger on the 7-fact bid, a model that answers from a function, rows put in the stored file."""

from __future__ import annotations

import asyncio

from ledger_kit import MORE, cite_all, make_bid

from fact_extractor import summaries as S
from fact_extractor.ledger import Ledger
from fact_extractor.llm import Scripted
from fact_extractor.summaries import stored

SECTION = S.BY_KEY

SUBMISSION_ROWS = [
    {"row": "Deadline", "text": "Bids due March 3", "fact_ids": ["f_d1"], "checked": True},
    {"row": "How to submit", "text": "By email", "fact_ids": ["f_s1"], "checked": True},
]


def model(answer=cite_all) -> Scripted:
    """A summary model: `answer(system, user)` returns the text or raises; `.asked` has every call."""
    return Scripted(completions=answer)


def ledger_of(tmp_path, facts=MORE) -> Ledger:
    return Ledger(make_bid(tmp_path, facts))


def seed(ledger: Ledger, sections: dict[str, list[dict]]) -> None:
    """Put rows in the summaries file as if they had been built from the facts as they are now."""
    state = ledger.state()
    saved = {}
    for key, rows in sections.items():
        facts = S.section_facts(S.BY_KEY[key], state.facts)
        saved[key] = {"rows": rows, "generated_at": "2026-01-01T00:00:00Z", "error": None,
                      "input_hash": S.input_hash(facts, S.decisions(state, facts))}
    stored.write(ledger.bid, {"sections": saved, "pinned": []})


async def settle(svc) -> None:
    await asyncio.wait_for(svc.wait_idle(), 5)
