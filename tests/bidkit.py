"""Shared by the bid tests: a bid in a temporary runs folder, documents put into it and read with a scripted model."""

from __future__ import annotations

from pathlib import Path

import pymupdf
from conftest import ScriptedClient, task_name, who_answer

from fact_extractor.bid import intake, process
from fact_extractor.bid.manifest import Bid, BidDocument, create_bid
from fact_extractor.bid.stored import Stored, stored_of
from fact_extractor.extract import Config
from fact_extractor.store import Layout, ResultStore

FAST = Config(backoff_base=0, warmup_timeout=1)


def pdf(*lines: str, step: int = 20) -> bytes:
    """A one-page PDF with each line on a line of its own."""
    doc = pymupdf.open()
    page = doc.new_page()
    for n, line in enumerate(lines):
        page.insert_text((72, 72 + step * n), line)
    return doc.tobytes()


def new_bid(tmp_path: Path, name: str = "Ulster", deal_id: str = "deal-1") -> Bid:
    return create_bid(Layout(tmp_path), name, deal_id)


def put(bid: Bid, data: bytes, file_name: str, **fields) -> BidDocument:
    """Add a file to the bid and set (and confirm) what the user says about it."""
    d = intake.add_document(bid, data, file_name)
    return intake.update_document(bid, d.no, **{"confirmed": True, **fields})


def reader(bid: Bid, client, cfg: Config = FAST, **opts) -> process.Reader:
    return process.Reader(bid, client, ResultStore(bid.layout), opts=process.Options(cfg=cfg, **opts))


async def read(bid: Bid, no: int, client: ScriptedClient, cfg: Config = FAST, **opts) -> Stored:
    """Read one confirmed document of the bid and return its stored result."""
    await reader(bid, client, cfg, **opts).extract(no)
    stored = stored_of(bid.layout, bid.document(no))
    assert stored is not None
    return stored


def fact(doc_no, doc_id, unit, text, cat="D", level=1, flags=(), replaced_by=""):
    """A bid fact as the build leaves it: document, level, flags, replacement and group fields all present."""
    return {
        "fact_id": f"f_{doc_id}_{unit}", "doc_id": doc_id, "doc_no": doc_no, "category": cat, "text": text, "source_text": text,
        "level": level, "flags": list(flags), "replaced_by": replaced_by, "stale": "", "relations": [],
        "group_id": "", "group_kind": "", "group_title": "",
        "citations": [{"id": unit, "page": 1, "page_label": "1", "doc_id": doc_id, "doc_no": doc_no}],
    }


async def add_call(bid, data, name="call.txt", **fields):
    """Upload a call, set its type, and let the stand-in model say who speaks each line."""
    d = intake.add_document(bid, data, name)
    intake.update_document(bid, d.no, playbook="call-transcript", **fields)
    return await process.read_voices(bid, d.no, ScriptedClient(who_answer))


def label_handler(rules: dict[str, str]):
    """Label a unit by the first keyword its line holds; state it in its own words."""

    def handler(req):
        kind = task_name(req)
        if kind not in ("LABEL", "STATE"):
            return "END|0\n"
        ids = [i.strip() for i in req.task.splitlines()[2].split(",")]
        lines = {ln[1:].partition("] ")[0]: ln.partition("] ")[2] for ln in req.document.splitlines() if ln.startswith("[")}
        out = []
        for i in ids:
            label = next((v for k, v in rules.items() if k in lines[i]), "-")
            out.append(f"{i}|{label if kind == 'LABEL' else (lines[i] if label != '-' else '-')}")
        return "\n".join(out) + f"\nEND|{len(ids)}\n"

    return handler


NOTES = b"# Deal notes\n\nExported 2026-08-14.\n\n## Money\n\nTheir budget is 90,000 dollars.\n\n- Chase the reference.\n"
CALL = (
    b"Meeting: Kickoff\nDate: 2026-08-12\n"
    b"[00:00:04] Dana Pike: The budget is fixed at 90,000 dollars.\n"
    b"[00:00:20] Tom Okafor: We plan a discount on the budget.\n"
    b"[00:00:31] Dana Pike: That would work for us.\n"
    b"[00:00:40] +1 845-555-0142: Maybe the budget grows.\n"
    b"[00:00:50] Tom Okafor: Noted.\n"
)
RULES = {"budget": "BUDGET", "work for us": "=", "Chase": "ACTION"}
