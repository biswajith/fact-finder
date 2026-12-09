"""Shared by the planned-Overview tests: section views as the summary service gives them, a bid that read several kinds of
document, and a library widget."""

from __future__ import annotations

from ledger_kit import MORE, cite, fact, make_bid

from fact_extractor.ledger import Ledger
from fact_extractor.summaries import card_results
from fact_extractor.summaries import layout as L
from fact_extractor.summaries import widgets as W
from fact_extractor.summaries.answer_hash import inputs_for
from fact_extractor.summaries.card_defs import SYSTEM_IDS
from fact_extractor.summaries.sections import SECTIONS

TITLES = {s.key: s.title for s in SECTIONS}
CITING = [{"row": "A", "text": "x", "fact_ids": ["f_1"], "checked": True}, {"row": "B", "text": "y", "fact_ids": [], "checked": False}]
EMPTY = [{"row": "A", "text": "not found", "fact_ids": [], "checked": False}]


def section(key: str, rows=CITING, *, written: bool = True, facts: int = 4, error: str | None = None) -> dict:
    """A section view: `written=False` is one never built, `error` one whose last write failed."""
    return {"key": key, "title": TITLES[key], "rows": rows if written else [], "generated_at": "2026-12-01T10:00:00Z" if written else None,
            "error": error, "fact_count": facts}


def sections(**over: dict) -> list[dict]:
    """All eight, written and citing facts, except the ones named: `scoring=dict(rows=EMPTY)` ..."""
    return [section(s.key, **over.get(s.key, {})) for s in SECTIONS]


def doc(no: int, playbook: str, **kw) -> dict:
    return {"no": no, "doc_id": f"d{no}", "file": f"{no}.pdf", "file_name": f"{no}.pdf", "playbook": playbook, "label": playbook,
            "status": "extracted", "confirmed": True, "result": f"r{no}", **kw}


def doc_fact(fid: str, cat: str, text: str, playbook: str, no: int) -> dict:
    return {**fact(fid, cat, text, [cite(f"p{no}.1", 1, text)]), "doc_id": f"d{no}", "doc_no": no, "playbook": playbook, "level": 2}


RFP_FACTS = [{**f, "doc_id": "d1", "doc_no": 1, "playbook": "rfp"} for f in MORE]
CALL_FACTS = [doc_fact("f_c1", "PRIORITY", "They want go-live before July", "call-transcript", 2),
              doc_fact("f_c2", "BUDGET", "Budget is about 2 million", "call-transcript", 2)]
NOTES_FACTS = [doc_fact("f_n1", "COMPETITOR", "Acme is the incumbent", "deal-notes", 3),
               doc_fact("f_n2", "ACTION", "Call the CIO by Friday", "deal-notes", 3)]
ADDENDUM_FACTS = [doc_fact("f_a1", "D", "Questions now due March 8", "change-addendum", 4)]

DOCS = [doc(1, "rfp"), doc(2, "call-transcript"), doc(3, "deal-notes"), doc(4, "change-addendum"), doc(5, "fill-in-template")]


def ledger_of(tmp_path, facts=None, documents=None, name: str = "b1") -> Ledger:
    """A bid that read an RFP, a call, our notes, an addendum and a form (which gave no fact)."""
    all_facts = facts if facts is not None else [*RFP_FACTS, *CALL_FACTS, *NOTES_FACTS, *ADDENDUM_FACTS]
    return Ledger(make_bid(tmp_path, all_facts, name=name, documents=DOCS if documents is None else documents))


def library_widget(layout, title: str = "Deadlines", scope: dict | None = None) -> str:
    """A library definition whose scope picks the three date facts of the RFP; returns its ID."""
    d = W.definition({"title": title, "about": f"Show {title}", "scope": scope or {"codes": ["D"], "words": ["due"]}},
                     shape="writeup", made="test")
    W.write_library(layout, [*W.read_library(layout), d])
    return d["id"]


def cols(bid) -> list[list[str]]:
    return L.read(bid.paths, W.card_ids(bid))["columns"]


def write(bid, key, *cited, error=""):
    """A stored result for a card: its answer cites these facts (an `error` makes it a failed run)."""
    inputs = inputs_for((), {}, documents=(), prompt="")
    card_results.save_result(bid, key, card_results.CardResult("run_1", "after_read", "x", tuple(cited), inputs, "h", error=error))


def write_all(bid, empty=(), failed=()):
    for key in SYSTEM_IDS:
        write(bid, key, *(() if key in empty else ("f_1",)), error="boom" if key in failed else "")
