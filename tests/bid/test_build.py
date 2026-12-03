"""The bid's fact list (bid/build.py): derived from the stored results, in issue order, with no model call."""

import json

from bidkit import CALL, NOTES, RULES, add_call, label_handler, new_bid, pdf, put, read
from conftest import ScriptedClient

from fact_extractor.bid import intake, process
from fact_extractor.bid.build import build
from fact_extractor.bid.manifest import list_bids
from fact_extractor.store import read_json


async def make_bid(tmp_path):
    bid = new_bid(tmp_path)
    rfp = put(bid, pdf("1. Scope", "The vendor must provide 24/7 support."), "RFP-1.pdf", issue_date="2026-07-20")
    notes = put(bid, NOTES, "deal.md", playbook="deal-notes", issue_date="2026-08-14")
    call = await add_call(bid, CALL)
    intake.update_document(bid, call.no, confirmed=True, speakers_confirmed=True, speakers=[
        {"name": "Dana Pike", "side": "buyer"}, {"name": "Tom Okafor", "side": "ours"}, {"name": "+1 845-555-0142", "side": "unknown"}])
    client = ScriptedClient(label_handler({**RULES, "must provide": "R"}))
    for no in (notes.no, call.no, rfp.no):  # not in issue order
        await read(bid, no, client)
    return bid


async def test_build_writes_the_fact_list_in_issue_order(tmp_path):
    bid = await make_bid(tmp_path)
    facts = build(bid)
    assert [f["doc_no"] for f in facts][0] == 1 and {f["doc_no"] for f in facts} == {1, 2, 3}
    order = [f["doc_no"] for f in facts]
    assert order == sorted(order, key=[1, 3, 2].index)  # rfp (07-20), call (08-12), notes (08-14)
    rfp = next(f for f in facts if f["doc_no"] == 1)
    assert (rfp["level"], rfp["playbook"], rfp["relations"], rfp["replaced_by"], rfp["stale"]) == (1, "rfp", [], "", "")
    assert rfp["citations"][0]["doc_id"] == "RFP-1" and rfp["citations"][0]["visibility"] == "external"
    note = next(f for f in facts if f["doc_no"] == 2)
    assert (note["level"], note["citations"][0]["level"], note["citations"][0]["visibility"]) == (4, 4, "internal")
    call = [f for f in facts if f["doc_no"] == 3]
    assert {c["level"] for f in call for c in f["citations"]} == {2, 3}
    assert all(c["doc_no"] == f["doc_no"] for f in facts for c in f["citations"])
    assert json.loads(bid.paths.facts.read_text()) == facts
    rep = json.loads(bid.paths.report.read_text())
    assert rep["bid_id"] == "ulster" and rep["doc_id"] == "ulster" and rep["run_id"] == "bid" and rep["facts"] == len(facts)
    assert [(d["doc_no"], d["playbook"]) for d in rep["documents"]] == [(1, "rfp"), (3, "call-transcript"), (2, "deal-notes")]
    assert rep["pages"] == 1 and "summaries" not in rep  # the summaries are the service's, not copied from a document
    assert build(bid) == facts  # deterministic
    assert not list(bid.folder.glob(".*tmp"))


async def test_a_bid_is_listed_once_as_a_bid_and_never_as_a_stored_result(tmp_path):
    empty = new_bid(tmp_path, "Empty")
    assert build(empty) == [] and not empty.paths.facts.exists()
    bid = await make_bid(tmp_path)
    build(bid)
    assert not list(tmp_path.glob("_bids/**/meta.json"))
    stored = read_json(bid.layout.index)["results"]
    assert {r["doc_id"] for r in stored if r["doc_id"] in ("RFP-1", "call", "deal", "ulster")} == {"RFP-1", "call", "deal"}
    listed = {b["bid_id"]: b for b in list_bids(bid.layout)}
    assert listed["empty"]["facts"] == 0 and listed["empty"]["run"] == "" and listed["empty"]["documents"] == 0
    assert listed["ulster"]["run"] == "_bids/ulster" and listed["ulster"]["documents"] == 3 and listed["ulster"]["facts"] > 0


async def test_a_bid_with_no_extracted_document_has_no_build(tmp_path):
    bid = new_bid(tmp_path)
    put(bid, pdf("1. Scope", "The vendor must provide 24/7 support."), "RFP-1.pdf", issue_date="2026-07-20")
    assert build(bid) == [] and process.needs_relate(bid) == [] and not bid.paths.facts.exists()
