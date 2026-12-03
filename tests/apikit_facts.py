"""Shared by the API route tests: the bid ids a route must refuse, a Decisions client that answers from a script, the
facts of a bid that cites an internal document, and a reader of the chat's event stream. No model is called."""

from __future__ import annotations

import json
from pathlib import Path

from apikit import PDF_DOCUMENT, make_pdf
from ledger_kit import MORE, cite, fact, make_bid

from fact_extractor.llm import DecisionCall, Predicted

# A bid id that names no bid: well formed but unknown, and the ones that try to leave the runs folder or are not an id.
UNKNOWN_BID = "nope"
BAD_BIDS = ["%2e%2e", "..%2Fx", "B1", "a%2Fb", "x" * 90, ".hidden", "a%00b", "%2e%2e%2f%2e%2e%2fetc", "b%201"]
ALL_NO_BID = [UNKNOWN_BID, *BAD_BIDS]


class TextDecisions:
    """A DecisionsClient: every predicate gets the probability `by_text` gives for the existing fact's text in its question
    (0.05 when none matches)."""

    def __init__(self, by_text: dict[str, float] | None = None) -> None:
        self.by_text = by_text or {}

    async def predicates(self, inputs, questions):  # type: ignore[no-untyped-def]
        probs = {k: next((p for t, p in self.by_text.items() if t in q), 0.05) for k, q in questions.items()}
        return Predicted(probs, DecisionCall(model="fake", seconds=0.0))

    async def choice(self, inputs, instructions, choices):  # type: ignore[no-untyped-def]
        raise AssertionError("not asked")


def post_award_fact():
    return fact("f_p1", "O", "Winner pays tax", [cite("p4.2", 4, "After award, the winner pays tax of $5,000.")],
                flags=["post-award", "risk"])


def internal_cite(cid: str, page: int, text: str) -> dict:  # type: ignore[type-arg]
    return {**cite(cid, page, text), "visibility": "internal", "doc_no": 2}


def facts_with_internal() -> list[dict]:  # type: ignore[type-arg]
    """Three facts: one cites a public and an internal document, one only an internal one, one only a public one."""
    mixed = fact("f_mix", "D", "Bids due March 3",
                 [cite("p1.1", 1, "Public: bids are due March 3."), internal_cite("p1.2", 1, "Secret: the customer wants March 3.")])
    inside = fact("f_in", "B", "The customer favours us", [internal_cite("p2.1", 2, "Secret: they like our bid.")])
    outside = fact("f_out", "S", "Submit by email", [cite("p3.1", 3, "Public: send by email.")])
    return [mixed, inside, outside]


def two_documents(tmp_path: Path, facts: list[dict] | None = None) -> None:  # type: ignore[type-arg]
    """A bid `b1` with a PDF (document 1) and a notes file that is not a PDF (document 2)."""
    notes = {**PDF_DOCUMENT, "no": 2, "doc_id": "notes", "file": "2_notes.md", "file_name": "notes.md"}
    bid = make_bid(tmp_path, MORE if facts is None else facts, documents=[PDF_DOCUMENT, notes])
    bid.paths.files.mkdir(parents=True, exist_ok=True)
    make_pdf(bid.paths.file("1_doc.pdf"))
    bid.paths.file("2_notes.md").write_text("# notes\n")


def events_of(text: str) -> list[dict]:  # type: ignore[type-arg]
    """The events of a server-sent stream; each is one `data: <json>` line closed by a blank line."""
    assert text.endswith("\n\n")
    out = []
    for block in text.split("\n\n")[:-1]:
        assert block.startswith("data: ") and "\n" not in block
        out.append(json.loads(block[len("data: "):]))
    return out
