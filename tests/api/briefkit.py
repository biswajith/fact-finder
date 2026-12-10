"""Shared by the Bids list and briefing tests: bids stored on disk (no model), the app over them, a reading held open."""

from __future__ import annotations

import threading
from pathlib import Path

from apikit import FakeRenderer, create_app, make_services, settings_for
from ledger_kit import FACTS, cite, fact, make_bid

from fact_extractor.bid.jobs import Outcome
from fact_extractor.bid.manifest import Bid
from fact_extractor.bid.steps import StepEvent
from fact_extractor.store import write_json

READ_AT = "2026-12-04T12:00:00+00:00"


def app_over(root: Path):
    return create_app(settings_for(root), make_services(root, renderer=FakeRenderer()))


def read_bid(root: Path, name: str = "b1", *, moved: bool = True, conflict: bool = False, due: str | None = None) -> Bid:
    """A bid whose addendum (read at READ_AT) moves the due date and, when asked, opens a conflict that holds a fact of its own."""
    rfp = {**fact("f_old", "D", "Due 2026-11-20", [cite("p1.1", 1, "Due Nov 20")], flags=["replaced"]), "doc_no": 1, "level": 1,
           "key": "proposal.due", "value": "2026-11-20", "doc_id": "RFP doc", "replaced_by": "f_new",
           "relations": [{"id": "r_1", "kind": "REPLACES", "rejected": False, "from": {"doc_id": "Addendum doc", "unit": "u", "fact_id": "f_new"},
                          "to": {"doc_id": "RFP doc", "unit": "u", "fact_id": "f_old"}}]}
    add = {**fact("f_new", "D", "Due 2026-12-04", [cite("p1.1", 1, "Due Dec 4")]), "doc_no": 2, "level": 1, "key": "proposal.due",
           "value": "2026-12-04", "doc_id": "Addendum doc"}
    docs = [{"no": 1, "doc_id": "RFP doc", "file": "1.txt", "file_name": "rfp.txt", "playbook": "rfp", "label": "RFP", "status": "extracted",
             "issue_date": "2026-10-01"},
            {"no": 2, "doc_id": "Addendum doc", "file": "2.txt", "file_name": "add.txt", "playbook": "change-addendum", "label": "Addendum 2",
             "issue_number": 2, "issue_date": "2026-10-10", "status": "extracted", "result": "res1"}]
    facts = [rfp, add] if moved else [{**fact("f_a", "D", "A", [cite("p1.1", 1, "A")]), "doc_id": "RFP doc"}]
    conflicts = [{"id": "d:1", "origin": "ladder", "kind": "document", "title": "Due date differs", "description": "",
                  "fact_ids": ["f_old", "f_new"], "reason": "levels disagree", "doc_id": "RFP doc", "closed_by": "", "status": "open",
                  "options": [{"label": "Keep", "text": "", "citation": None, "changes": []}]}] if conflict else []
    bid = make_bid(root.parent, facts, conflicts, name=name, documents=docs, runs=root)
    write_json(bid.layout.result("Addendum doc", "res1").meta, {"created": READ_AT})
    if due:
        bid.edit(lambda m: setattr(m, "due", due))
    return bid


def plain_bid(root: Path, name: str, documents: int = 0) -> Bid:
    """A bid never read: a manifest (with `documents` uploaded entries) and no fact list."""
    from fact_extractor.bid.manifest import create_bid
    from fact_extractor.store import Layout

    bid = create_bid(Layout(root), name)
    if documents:
        manifest = bid.manifest().to_json()
        manifest["documents"] = [{"no": i, "doc_id": f"d{i}", "file": f"{i}.txt", "file_name": f"{i}.txt", "playbook": "rfp"}
                                 for i in range(1, documents + 1)]
        write_json(bid.paths.manifest, manifest)
    return bid


class Hold:
    """A reading job that reports `steps` and then waits until `release()`."""

    def __init__(self, services, bid_id: str, steps: list[StepEvent]) -> None:
        self.gate = threading.Event()
        self.started = threading.Event()

        def work(say):
            for s in steps:
                say(s)
            self.started.set()
            self.gate.wait(10)
            return Outcome("done", f"_bids/{bid_id}")

        services.jobs.submit(bid_id, work)
        assert self.started.wait(10)

    def release(self) -> None:
        self.gate.set()


__all__ = ["FACTS", "Hold", "StepEvent", "app_over", "plain_bid", "read_bid"]
