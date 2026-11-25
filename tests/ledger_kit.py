"""Shared by the bid and ledger tests: a bid of no documents whose build holds the facts a test gives, and the ledger on it."""

from __future__ import annotations

from pathlib import Path

from fact_extractor.bid.manifest import Bid, create_bid
from fact_extractor.ledger import Checker, Ledger
from fact_extractor.store import Layout, write_json


def cite(cid, page, text, section="S"):
    return {"id": cid, "page": page, "page_label": str(page), "section": section, "text": text, "bbox": [1, 2, 30, 40]}


def fact(fid, cat, text, cites, **kw):
    return {"fact_id": fid, "doc_id": "doc", "run_id": "run1", "category": cat, "text": text, "citations": cites,
            "flags": kw.get("flags", []), "status": kw.get("status", "valid"), "note": "", "conflicts": kw.get("conflicts", [])}


FACTS = [
    fact("f_b1", "B", "Buyer is the County", [cite("p1.1", 1, "The County seeks bids.")]),
    fact("f_d1", "D", "Bids due March 3", [cite("p1.2", 1, "Bids are due March 3.", "Schedule")],
         status="conflict", conflicts=["f_q1"], flags=["mandatory"]),
    fact("f_d2", "D", "Bids due March 5", [cite("p5.1", 5, "Bids are due March 5.", "Term")]),
    fact("f_q1", "Q", "Due date is given twice",
         [cite("p1.2", 1, "Bids are due March 3.", "Schedule"), cite("p5.1", 5, "Bids are due March 5.", "Term")]),
    fact("f_r1", "R", "Vendor must keep 24/7 support", [cite("p3.1", 3, "Vendor shall give support.")]),
]


MORE = [*FACTS, fact("f_d3", "D", "Questions due March 1", [cite("p2.1", 2, "Questions by March 1.")]),
        fact("f_s1", "S", "Submit by email", [cite("p4.1", 4, "Send by email.")])]


def cite_all(system: str, user: str) -> str:
    """What a summary model answers: every row of the prompt, citing every numbered fact."""
    rows = [line.split("|")[0] for line in system.splitlines() if line.endswith("|text|fact numbers")]
    nums = ",".join(line.split("|")[0] for line in user.splitlines() if line[:1].isdigit())
    return "\n".join(f"{r}|About {r.lower()}|{nums}" for r in rows) + f"\nEND|{len(rows)}"


def make_bid(tmp_path: Path, facts: list[dict], conflicts: list[dict] | None = None, name: str = "b1",
             documents: list[dict] | None = None, runs: Path | None = None) -> Bid:
    """A bid whose build is `facts` (and `conflicts`): enough for the ledger, which reads only the build and the log.
    `documents` are manifest entries (`no`, `playbook`, `file_name`, ...) for the tests that need to name documents."""
    bid = create_bid(Layout(runs or tmp_path / "runs"), name)
    write_json(bid.paths.facts, facts)
    write_json(bid.paths.conflicts, conflicts if conflicts is not None else [])
    if documents:
        manifest = bid.manifest().to_json()
        manifest["documents"] = documents
        write_json(bid.paths.manifest, manifest)
    return bid


def make_run(root: Path, name: str = "b1", facts: list[dict] | None = None) -> Path:
    """A bid called `name` in the runs folder `root`, built from `facts`; returns its `build/` folder (where `facts.json`,
    `conflicts.json` and `report.json` are). The page opens it as the run `_bids/<name>`."""
    return make_bid(root, FACTS if facts is None else facts, name=name, runs=root).paths.build


def make_ledger(tmp_path: Path, facts: list[dict], conflicts: list[dict] | None = None, checker: Checker | None = None) -> Ledger:
    return Ledger(make_bid(tmp_path, facts, conflicts), checker)


def make_space(tmp_path: Path, facts: list[dict] | None = None, name: str = "b1", conflicts: list[dict] | None = None,
               documents: list[dict] | None = None):
    """The web layer's view of a bid whose build is `facts`."""
    from fact_extractor.web.space import Space

    return Space(make_bid(tmp_path, FACTS if facts is None else facts, conflicts, name, documents))
