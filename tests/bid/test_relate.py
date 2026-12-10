"""RELATE (bid/relate.py), the hold-back of section references, and relations in the bid's fact list."""

import json

import pytest
from bidkit import FAST, new_bid, pdf, put, reader, read
from conftest import ScriptedClient, task_name

from fact_extractor import playbooks
from fact_extractor.bid import intake, process, relate
from fact_extractor.bid.build import build
from fact_extractor.bid.relate import Candidate, Earlier, Relating, Row
from fact_extractor.bid.steps import StepEvent
from fact_extractor.bid.stored import stored_of
from fact_extractor.domain.units import Tagged, Unit
from fact_extractor.ledger import Ledger, NotFound


def tagged(doc_id, *rows) -> Tagged:
    """A document from (unit id, kind, text) rows."""
    anchors = {i: Unit(i, k, t, 1, "1", "") for i, k, t in rows}
    return Tagged(doc_id, "".join(f"[{i}] {t}\n" for i, _, t in rows), anchors, 1)


def fact(doc_id, unit, text, cat="D"):
    return {"fact_id": f"f_{doc_id}_{unit}", "doc_id": doc_id, "category": cat, "text": text, "citations": [{"id": unit}]}


# --- parse ---------------------------------------------------------------------------------


def batch():
    return [
        Row("p1.1", "d2:p1.1", "Due date is changed.", (
            Candidate("d1:p2.31", 1, "p2.31", "Due June 10.", False),
            Candidate("d1:p9.h4", 1, "p9.h4", "3.17 Format", True))),
        Row("p1.2", "d2:p1.2", "Add a form.", ()),
        Row("p1.3", "d2:p1.3", "No change.", ()),
    ]


def test_parse_keeps_good_lines_and_drops_bad_ones():
    kinds = playbooks.load("change-addendum").relations
    text = "\n".join([
        "d2:p1.1|REPLACES|d1:p2.31, d1:p9.h4",  # two targets
        "d2:p1.2|ADDS|",
        "d2:p1.3|DESTROYS|",  # not a kind
        "d9:p1.4|NONE|",  # not a unit of the batch
        "END|4",
    ])
    got = relate.parse(text, batch(), kinds)
    assert got == {"p1.1": ("REPLACES", [(1, "p2.31"), (1, "p9.h4")]), "p1.2": ("ADDS", [])}
    assert relate.parse("d2:p1.1|REPLACES|d1:p7.7", batch(), kinds) == {}  # a target that was not a candidate
    assert relate.parse("d2:p1.1|REPLACES|d1:p2.31", batch(), ("ADDS", "NONE")) == {}  # a kind the playbook does not offer
    assert relate.parse("p1.1|replaces|D1:P2.31\nd2:p1.1|NONE|", batch(), kinds) == {"p1.1": ("REPLACES", [(1, "p2.31")])}
    assert relate.parse("d2:p1.1|CONFIRMS|d1:p2.31", batch(), playbooks.load("call-transcript").relations)["p1.1"][0] == "CONFIRMS"
    # "no target" in words is no target; a field naming an ID that was not a candidate is still dropped
    assert relate.parse("d2:p1.1|ADDS|no target\nd2:p1.2|NONE|-", batch(), kinds) == {"p1.1": ("ADDS", []), "p1.2": ("NONE", [])}
    assert relate.parse("d2:p1.1|ADDS|no target, d1:p7.7", batch(), kinds) == {}


def test_the_prompt_shows_units_candidates_and_only_the_kinds_of_the_playbook():
    task = relate.relate_task(batch())
    assert "[d2:p1.1] Due date is changed.\n  > [d1:p2.31] Due June 10.\n  > [d1:p9.h4] (heading) 3.17 Format" in task
    assert task.endswith("After the last line write: END|3")
    sys_call = relate.system(playbooks.load("call-transcript").relations)
    assert "- CONFIRMS:" in sys_call and "- REPLACES:" not in sys_call and "- REMOVES:" not in sys_call
    assert "- REPLACES:" in relate.system(playbooks.load("change-addendum").relations)


def test_a_spoken_unit_is_shown_with_who_said_it_and_their_side():
    """Without the side, a buyer's "our site" reads as the bidder's site, and RELATE finds a disagreement that is not there."""
    call = Tagged("CALL", "", {
        "p1.1": Unit("p1.1", "sentence", "Training happens at our site.", 1, "1", "", speaker="Ana Ruiz", side="buyer"),
        "p1.2": Unit("p1.2", "sentence", "Agreed.", 1, "1", "", side="other-buyer"),
        "p1.3": Unit("p1.3", "sentence", "We bring the trainers.", 1, "1", "", speaker="Joe Park", side="ours")}, 1)
    rfp = tagged("RFP", ("p2.1", "sentence", "Training is held at the buyer's offices."))
    rows = relate.build_rows(2, rfp, {"p2.1": [(1, "p1.1"), (1, "p1.2"), (1, "p1.3")]},
                             earlier=[Earlier(1, call, [])], unit_ids=["p2.1"])
    task = relate.relate_task(rows)
    assert "[d2:p2.1] Training is held at the buyer's offices.\n" in task  # a written unit has no speaker
    assert "  > [d1:p1.1] (Ana Ruiz, buyer) Training happens at our site." in task
    assert "  > [d1:p1.2] (buyer's adviser) Agreed." in task
    assert "  > [d1:p1.3] (Joe Park, bidder) We bring the trainers." in task
    spoken = relate.build_rows(2, call, {}, earlier=[], unit_ids=["p1.1"])  # a call read against earlier documents
    assert "[d2:p1.1] (Ana Ruiz, buyer) Training happens at our site." in relate.relate_task(spoken)
    assert "read we, our and us in it as that side" in relate.system()


# --- candidates ----------------------------------------------------------------------------


def test_candidates_include_a_fact_that_shares_a_date_and_a_heading_for_a_reference():
    rfp = tagged(
        "RFP",
        ("p1.1", "sentence", "Proposals are due June 10, 2026."), ("p1.2", "sentence", "Vendors must carry insurance."),
        ("p2.1", "heading", "3.17 Proposal Format"), ("p2.2", "sentence", "Limit of 30 pages."),
        ("p3.1", "heading", "4.1 Insurance"), ("p3.2", "sentence", "Site visit on June 3, 2026."),
    )
    facts = [fact("RFP", "p1.1", "Proposals due June 10, 2026"), fact("RFP", "p1.2", "Vendor carries insurance"),
             fact("RFP", "p2.2", "Limit 30 pages"), fact("RFP", "p3.2", "Site visit June 3, 2026")]
    add = tagged(
        "ADD1", ("p1.1", "sentence", "The date of the opening is June 10, 2026."), ("p1.2", "sentence", "Section 3.17 is deleted."),
        ("p1.3", "sentence", "Nothing else is changed."),
    )
    got = relate.candidates(add, [Earlier(1, rfp, facts)], ["p1.2"])
    assert got["p1.1"][0] == (1, "p1.1")  # shares the date: first, before the facts that only share words
    assert got["p1.2"][0] == (1, "p2.1")  # the heading that carries the section number comes first
    assert (1, "p2.1") not in got["p1.1"]  # headings only for a unit with a reference
    assert all(len(v) <= relate.MAX_CANDIDATES for v in got.values())
    assert set(got) == {"p1.1", "p1.2", "p1.3"}
    # more than 12 earlier facts: still at most 12, the best by rare words first
    many = tagged("BIG", *[(f"p1.{n}", "sentence", f"Requirement {n} concerns widgets of kind {n}.") for n in range(1, 30)])
    cands = relate.candidates(tagged("A", ("p1.1", "sentence", "Widgets of kind 7 change.")),
                              [Earlier(1, many, [fact("BIG", f"p1.{n}", f"Requirement {n}") for n in range(1, 30)])], [])
    assert 0 < len(cands["p1.1"]) <= 12


# --- the call ------------------------------------------------------------------------------


async def test_relate_asks_in_batches_asks_again_for_missing_units_and_records_the_rest():
    rfp = tagged("RFP", ("p1.1", "sentence", "Proposals are due June 10, 2026."))
    rows = [("p1.%d" % n, "sentence", f"Statement {n} about the due date June 10, 2026.") for n in range(1, 36)]
    add = tagged("ADD1", *rows)
    seen = []

    def handler(req):
        units_in = [ln[1:].partition("] ")[0] for ln in req.task.splitlines() if ln.startswith("[d2:")]
        seen.append(units_in)
        if req.task.startswith("TASK RELATE") and "d2:p1.35" in units_in and len(units_in) == 1:
            return ""  # the second ask for the one unit fails too
        answered = units_in[:-1] if len(units_in) == 5 else units_in  # the first batch of the second part leaves one out
        return "\n".join(f"{u}|CONFIRMS|d1:p1.1" for u in answered) + f"\nEND|{len(answered)}"

    client = ScriptedClient(handler)
    pb = playbooks.load("change-addendum")
    out = await relate.relate(Relating(add, 2, pb, [Earlier(1, rfp, [fact("RFP", "p1.1", "Due June 10, 2026")])]), client, FAST)
    assert [len(s) for s in seen] == [30, 5, 1] and out["against"] == ["RFP"]
    assert out["incomplete"] == ["p1.35"] and len(out["units"]) == 35
    row = next(r for r in out["units"] if r["unit"] == "p1.2")
    assert row == {"unit": "p1.2", "kind": "CONFIRMS", "targets": [{"doc_id": "RFP", "unit": "p1.1"}],
                   "candidates": [{"doc_id": "RFP", "unit": "p1.1"}]}
    assert next(r for r in out["units"] if r["unit"] == "p1.35")["kind"] == ""
    assert [c["name"] for c in out["calls"]] == ["RELATE1", "RELATE2", "RELATE1b"] and out["calls"][-1]["status"] == "incomplete"
    assert {r.system for r in client.requests} == {relate.system(pb.relations)} and all(r.document == "" for r in client.requests)


async def test_a_document_with_nothing_earlier_makes_no_call():
    client = ScriptedClient(lambda r: pytest.fail("a model call"))
    pb = playbooks.load("deal-notes")
    out = await relate.relate(Relating(tagged("N", ("p1.1", "sentence", "Hello.")), 1, pb, []), client, FAST)
    assert out == {"playbook": "deal-notes@1", "against": [], "units": [], "incomplete": [], "held_refs": [], "ref_units": [], "calls": []}
    assert client.requests == []


# --- a bid with an addendum -----------------------------------------------------------------


def handler(req):
    """Label a unit by its first keyword, find one section reference, answer RELATE from the candidates shown."""
    kind = task_name(req)
    if kind in ("LABEL", "STATE"):
        ids = [i.strip() for i in req.task.splitlines()[2].split(",")]
        lines = {ln[1:].partition("] ")[0]: ln.partition("] ")[2] for ln in req.document.splitlines() if ln.startswith("[")}
        out = []
        for i in ids:
            label = "D" if "due" in lines[i] else "R" if "must" in lines[i] else "-"
            out.append(f"{i}|{label if kind == 'LABEL' else (lines[i] if label != '-' else '-')}")
        return "\n".join(out) + f"\nEND|{len(ids)}\n"
    if kind == "XREF":
        for ln in req.document.splitlines():
            if "Section 3.15" in ln:
                return f"REF|{ln[1:].partition('] ')[0]}|Section 3.15|none|section|\nEND|1\n"
        return "END|0\n"
    if kind == "RELATE":
        found, out = [], []
        for ln in req.task.splitlines():
            if ln.startswith("[d"):
                found.append((ln[1:].partition("] ")[0], ln.partition("] ")[2], []))
            elif ln.startswith("  > ["):
                found[-1][2].append((ln[5:].partition("]")[0], ln.partition("] ")[2]))
        for token, text, cands in found:
            hit = next((c for c, t in cands if "June 10" in t), None)
            out.append(f"{token}|REPLACES|{hit}" if "changed to" in text and hit else f"{token}|NONE|")
        return "\n".join(out) + f"\nEND|{len(out)}\n"
    return "END|0\n"


RFP_PDF = pdf("Proposals are due June 10, 2026.", "The vendor must provide 24/7 support.", step=60)
ADD_PDF = pdf("The proposal due date is changed to June 24, 2026.", "Section 3.15 of the RFP is deleted.", step=60)


async def make_bid(tmp_path):
    bid = new_bid(tmp_path)
    rfp = put(bid, RFP_PDF, "RFP.pdf", issue_date="2026-07-01")
    add = put(bid, ADD_PDF, "ADD1.pdf", playbook="change-addendum", issue_number=1, issue_date="2026-08-01")
    client = ScriptedClient(handler)
    await read(bid, rfp.no, client)
    steps = []
    saved = await read(bid, add.no, client, on_step=steps.append)
    return bid, client, saved, steps, rfp.no, add.no


async def test_an_addendum_is_related_to_the_rfp_and_a_held_reference_becomes_a_q_fact(tmp_path):
    bid, client, saved, steps, rfp_no, add_no = await make_bid(tmp_path)
    rel = saved.relations()
    assert rel["against"] == ["RFP"] and rel["playbook"] == "change-addendum@1" and rel["incomplete"] == []
    changed = next(r for r in rel["units"] if r["kind"] == "REPLACES")
    assert changed["targets"] == [{"doc_id": "RFP", "unit": "p1.1"}]
    assert [h["text"] for h in rel["held_refs"]] == ["Section 3.15"] and rel["ref_units"] == [rel["held_refs"][0]["unit"]]
    facts = saved.facts()
    [q] = [f for f in facts if f["category"] == "Q"]
    assert "Section 3.15" in q["text"] and "which was not found in the earlier documents" in q["text"] and q["from_held"] is True
    assert q["level"] == 1 and saved.report()["facts"] == len(facts) and saved.report()["by_category"]["Q"] == 1
    assert saved.report()["xref_conflicts"] == 0  # the reference was held, not written as a contradiction
    calls = saved.report()["relate_calls"]
    assert [c["name"] for c in calls] == ["RELATE1"] and calls[0]["usage"]["input_tokens"] > 0
    assert any(s.step == "relate" and s.status == "done" for s in steps)
    assert rel["prompts"] == [relate.relate_prompt(playbooks.load("change-addendum").relations)]
    meta = json.loads(saved.paths.meta.read_text())
    assert meta["prompts"]["label"] and set(meta["prompts"]) == {"system", "label", "state", "check", "xref"}
    assert "calls" not in rel


async def test_the_first_rfp_relates_to_nothing_and_the_bid_applies_the_stored_ones(tmp_path):
    bid, client, saved, steps, rfp_no, add_no = await make_bid(tmp_path)
    first = stored_of(bid.layout, bid.document(rfp_no))
    assert first.relations()["against"] == [] and first.relations()["units"] == [] and first.report()["relate_calls"] == []
    assert "prompts" not in first.relations()  # nothing was asked
    facts = build(bid)
    old = next(f for f in facts if f["doc_no"] == rfp_no and f["category"] == "D")
    new = next(f for f in facts if f["doc_no"] == add_no and f["category"] == "D")
    assert "replaced" in old["flags"] and old["replaced_by"] == new["fact_id"] and old["text"].startswith("Proposals are due June 10")
    assert old["relations"][0] == new["relations"][0] and old["relations"][0]["from"]["fact_id"] == new["fact_id"]
    assert json.loads(bid.paths.conflicts.read_text()) == []
    assert process.needs_relate(bid) == []


async def test_a_notes_file_with_no_earlier_buyer_document_stores_empty_relations(tmp_path):
    bid = new_bid(tmp_path, "Solo", "")
    d = put(bid, b"# Notes\n\nThe budget is fixed.\n", "n.md", playbook="deal-notes", issue_date="2026-08-14")
    client = ScriptedClient(lambda r: "END|0\n" if task_name(r) != "RELATE" else pytest.fail("RELATE called"))
    saved = await read(bid, d.no, client)
    rel = saved.relations()
    assert rel["against"] == [] and rel["units"] == [] and "RELATE" not in {task_name(r) for r in client.requests}
    assert saved.report()["relate_calls"] == []


async def test_a_document_added_before_an_extracted_addendum_makes_its_relations_stale(tmp_path):
    bid, client, saved, steps, rfp_no, add_no = await make_bid(tmp_path)
    contract = put(bid, pdf("Payment is due in 30 days.", "The vendor must insure.", step=60), "CONTRACT.pdf", issue_date="2026-06-01")
    await read(bid, contract.no, client)  # sorts before the RFP
    assert process.needs_relate(bid) == [rfp_no, add_no]  # the RFP is now read against the contract too
    assert len(build(bid)) > 0  # applies what is stored; does not crash
    n = len(client.requests)
    r = reader(bid, client)
    await r.relate_again(add_no)
    assert {task_name(r) for r in client.requests[n:]} == {"RELATE"}  # only RELATE ran
    again = stored_of(bid.layout, bid.document(add_no))
    assert again.relations()["against"] == ["CONTRACT", "RFP"] and process.needs_relate(bid) == [rfp_no]
    assert len([f for f in again.facts() if f.get("from_held")]) == 1  # the Q fact was replaced, not doubled
    assert len(again.report()["relate_calls"]) == 1 and bid.document(add_no).status == "extracted"
    await r.relate_again(rfp_no)  # an RFP is read against the documents before it too
    assert stored_of(bid.layout, bid.document(rfp_no)).relations()["against"] == ["CONTRACT"] and process.needs_relate(bid) == []


async def shared_bid(tmp_path):
    """Bid A read in full (RFP + ADD1); its folder is the runs folder the other bids share."""
    a = new_bid(tmp_path, "Alpha", "deal-a")
    rfp = put(a, RFP_PDF, "RFP.pdf", issue_date="2026-07-01")
    add = put(a, ADD_PDF, "ADD1.pdf", playbook="change-addendum", issue_number=1, issue_date="2026-08-01")
    client = ScriptedClient(handler)
    await read(a, rfp.no, client)
    await read(a, add.no, client)
    return a, add.no


async def test_a_second_bid_that_relates_a_shared_reading_again_gets_its_own_copy(tmp_path):
    a, a_add = await shared_bid(tmp_path)
    mine = a.document(a_add).result
    units_a = stored_of(a.layout, a.document(a_add)).unit_rows()
    b = new_bid(tmp_path, "Beta", "deal-b")
    put(b, pdf("Payment is due in 30 days.", "The vendor must insure.", step=60), "CONTRACT.pdf", issue_date="2026-06-01")
    put(b, RFP_PDF, "RFP.pdf", issue_date="2026-07-01")
    put(b, ADD_PDF, "ADD1.pdf", playbook="change-addendum", issue_number=1, issue_date="2026-08-01")
    _, failed = await reader(b, ScriptedClient(handler)).run(None)
    assert failed == []
    untouched = stored_of(a.layout, a.document(a_add))
    assert a.document(a_add).result == mine and untouched.relations()["against"] == ["RFP"]
    assert process.needs_relate(a) == []
    copy = stored_of(b.layout, b.document(3))
    assert b.document(3).result != mine and copy.relations()["against"] == ["CONTRACT", "RFP"]
    assert json.loads(copy.paths.meta.read_text())["copied_from"] == mine
    assert copy.unit_rows() == units_a and process.needs_relate(b) == []


async def test_an_earlier_document_of_the_same_name_but_other_content_is_related_again(tmp_path):
    a, a_add = await shared_bid(tmp_path)
    mine = a.document(a_add).result
    other = pdf("The vendor must hold insurance.", "Proposals are due July 1, 2026.", step=60)
    g = new_bid(tmp_path, "Gamma", "deal-g")
    rfp = put(g, other, "RFP.pdf", issue_date="2026-07-01")
    put(g, ADD_PDF, "ADD1.pdf", playbook="change-addendum", issue_number=1, issue_date="2026-08-01")
    _, failed = await reader(g, ScriptedClient(handler)).run(None)
    assert failed == []
    assert stored_of(g.layout, g.document(2)).relations()["against_sha256"] == {"RFP": rfp.sha256}
    insurance = next(f for f in build(g) if f["text"] == "The vendor must hold insurance.")
    assert "replaced" not in insurance["flags"]
    assert a.document(a_add).result == mine and process.needs_relate(a) == []


async def test_an_answer_stored_before_files_were_kept_is_compared_by_id(tmp_path):
    bid, client, saved, steps, rfp_no, add_no = await make_bid(tmp_path)
    for no in (rfp_no, add_no):
        path = stored_of(bid.layout, bid.document(no)).paths.relations
        rel = json.loads(path.read_text())
        rel.pop("against_sha256", None)
        path.write_text(json.dumps(rel))
    assert process.needs_relate(bid) == []


async def test_rejecting_a_relation_makes_the_fact_current_again_and_undo_restores_it(tmp_path):
    bid, client, saved, steps, rfp_no, add_no = await make_bid(tmp_path)
    build(bid)
    ws = Ledger(bid)
    old = next(f for f in ws.state().facts if f["doc_no"] == rfp_no and f["category"] == "D")
    rid = old["relations"][0]["id"]
    assert "replaced" in old["flags"]
    entry = ws.reject_relation(rid)
    assert entry["op"] == "reject_relation" and entry["fields"]["relation_id"] == rid
    after = ws.state().get(old["fact_id"])
    assert "replaced" not in after["flags"] and after["relations"] == [] and after["replaced_by"] == ""
    assert ws.corrections()[0]["description"].startswith("Rejected the relation REPLACES")
    with pytest.raises(NotFound):
        ws.reject_relation(rid)  # it is no longer on any fact
    ws.undo(entry["id"])
    assert "replaced" in ws.state().get(old["fact_id"])["flags"]
    ws.reject_relation(rid)
    ws.undo(ws.log()[-1]["id"])
    assert "replaced" in ws.state().get(old["fact_id"])["flags"]
    # a rebuild keeps the rejection while it is live
    ws.reject_relation(rid)
    build(bid)
    assert "replaced" not in ws.state().get(old["fact_id"])["flags"]


async def test_a_fact_added_to_a_bid_can_cite_a_unit_of_a_document(tmp_path):
    bid, client, saved, steps, rfp_no, add_no = await make_bid(tmp_path)
    build(bid)
    ws = Ledger(bid)
    f = ws.add({"category": "D", "text": "Proposals are due June 24", "citation_ids": [f"d{add_no}:p1.1", "d9:p1.1", "p1.1"]})
    assert [(c["doc_id"], c["doc_no"], c["id"], c["level"]) for c in f["citations"]] == [("ADD1", add_no, "p1.1", 1)]
    assert f["unresolved_ids"] == ["d9:p1.1", "p1.1"] and f["doc_no"] == add_no and f["citations"][0]["visibility"] == "external"
    assert f["fact_id"] in {x["fact_id"] for x in ws.state().facts}


# --- asking again for the units left unanswered ---------------------------------------------


async def test_relate_only_asks_the_units_it_is_given_and_merges_with_the_stored_answers():
    rfp = tagged("RFP", ("p1.1", "sentence", "Proposals are due June 10, 2026."))
    add = tagged("ADD1", *[("p1.%d" % n, "sentence", f"Statement {n} about the due date June 10, 2026.") for n in range(1, 6)])
    pb = playbooks.load("change-addendum")
    earlier = [Earlier(1, rfp, [fact("RFP", "p1.1", "Due June 10, 2026")])]
    first = await relate.relate(Relating(add, 2, pb, earlier), ScriptedClient(lambda r: ""), FAST)  # nothing answered
    assert first["incomplete"] == ["p1.1", "p1.2", "p1.3", "p1.4", "p1.5"]
    seen = []

    def handler(req):
        units_in = [ln[1:].partition("] ")[0] for ln in req.task.splitlines() if ln.startswith("[d2:")]
        seen.append(units_in)
        return "\n".join(f"{u}|CONFIRMS|d1:p1.1" for u in units_in if u != "d2:p1.4") + f"\nEND|{len(units_in)}"

    second = await relate.relate(Relating(add, 2, pb, earlier, only=first["incomplete"][:3], stored=first), ScriptedClient(handler), FAST)
    assert seen[0] == ["d2:p1.1", "d2:p1.2", "d2:p1.3"] and len(seen) == 1
    assert [u["kind"] for u in second["units"]] == ["CONFIRMS"] * 3 + ["", ""] and second["incomplete"] == ["p1.4", "p1.5"]
    seen.clear()
    third = await relate.relate(Relating(add, 2, pb, earlier, only=second["incomplete"], stored=second), ScriptedClient(handler), FAST)
    assert seen == [["d2:p1.4", "d2:p1.5"], ["d2:p1.4"]]  # one re-ask for the unit the answer left out
    assert [u["kind"] for u in third["units"]] == ["CONFIRMS", "CONFIRMS", "CONFIRMS", "", "CONFIRMS"] and third["incomplete"] == ["p1.4"]
    assert third["units"][0] == second["units"][0] and [c["name"] for c in third["calls"]] == ["RELATE1", "RELATE1b"]
    now = relate.relate_prompt(pb.relations)
    assert first["prompts"] == second["prompts"] == third["prompts"] == [now]
    stored_before = {k: v for k, v in second.items() if k != "prompts"}  # answers kept from before wordings were recorded
    kept = await relate.relate(Relating(add, 2, pb, earlier, only=second["incomplete"], stored=stored_before), ScriptedClient(handler), FAST)
    assert kept["prompts"] == sorted(["unknown", now])


async def unanswered_bid(tmp_path):
    bid, client, saved, steps, rfp_no, add_no = await make_bid(tmp_path)
    path = saved.paths.relations
    rel = json.loads(path.read_text())
    changed = next(r for r in rel["units"] if r["kind"] == "REPLACES")
    changed.update(kind="", targets=[])
    rel["incomplete"] = [changed["unit"]]
    path.write_text(json.dumps(rel))
    return bid, add_no, changed["unit"]


async def test_a_document_asks_again_only_for_its_incomplete_units(tmp_path):
    bid, add_no, unit = await unanswered_bid(tmp_path)
    assert process.incomplete_relations(bid) == {add_no: [unit]}
    client = ScriptedClient(handler)
    steps = []
    await reader(bid, client, on_step=steps.append).relate_again(add_no, only_incomplete=True)
    asked = [ln for r in client.requests for ln in r.task.splitlines() if ln.startswith("[d2:")]
    assert len(asked) == 1 and asked[0].startswith(f"[d{add_no}:{unit}]")
    again = stored_of(bid.layout, bid.document(add_no))
    rel = again.relations()
    assert rel["incomplete"] == [] and next(r for r in rel["units"] if r["unit"] == unit)["kind"] == "REPLACES"
    assert process.incomplete_relations(bid) == {}
    assert [c["name"] for c in again.report()["relate_calls"]] == ["RELATE1", "RELATE1"]  # the new call is added
    assert steps[-1] == StepEvent(add_no, "relate", "done", "1 units asked again")


async def test_a_bid_run_asks_again_then_builds(tmp_path):
    bid, add_no, unit = await unanswered_bid(tmp_path)
    client = ScriptedClient(handler)
    n, failed = await reader(bid, client).run(None)
    assert failed == [] and n > 0
    assert f"[d{add_no}:{unit}]" in "".join(r.task for r in client.requests if task_name(r) == "RELATE")
    assert process.incomplete_relations(bid) == {}
    assert bid.paths.facts.is_file()
    asked = len(client.requests)
    n, failed = await reader(bid, client).run(None)  # nothing is waiting for an answer
    assert failed == [] and not [r for r in client.requests[asked:] if task_name(r) == "RELATE"]


async def test_a_fact_added_to_a_bid_with_no_findable_source_is_refused(tmp_path):
    from fact_extractor.ledger import BadRequest

    bid, client, saved, steps, rfp_no, add_no = await make_bid(tmp_path)
    build(bid)
    ws = Ledger(bid)
    with pytest.raises(BadRequest, match=r"d<no>:<unit ID>"):
        ws.add({"category": "D", "text": "Proposals are due June 24", "citation_ids": ["p1.1"]})
    assert ws.log() == []


async def test_chat_sees_bid_citations_with_their_document(tmp_path):
    from fact_extractor.chat.tools_read import fact_full as _fact_full

    bid, client, saved, steps, rfp_no, add_no = await make_bid(tmp_path)
    build(bid)
    ws = Ledger(bid)
    f = next(x for x in ws.state().facts if x["citations"])
    ids = [c["id"] for c in _fact_full(f)["citations"]]
    assert ids[0] == f"d{f['citations'][0]['doc_no']}:{f['citations'][0]['id']}"
    added = ws.add({"category": "D", "text": "Proposals are due June 24", "citation_ids": ids[:1]})
    assert added["citations"] and not added["unresolved_ids"]


# --- rules shown to every unit ----------------------------------------------------------------


def test_the_earlier_rules_are_shown_once_and_any_unit_may_target_them():
    rfp = tagged("RFP", ("p1.1", "sentence", "Talking to staff other than the named officer disqualifies a bidder."),
                 ("p1.2", "sentence", "Proposals are due June 10, 2026."))
    facts = [fact("RFP", "p1.1", "Talking to staff other than the named officer disqualifies a bidder.", cat="X"),
             fact("RFP", "p1.2", "Proposals are due June 10, 2026.")]
    notes = tagged("NOTES", ("p1.1", "sentence", "Email our audit report straight to their engineer."),
                   ("p1.2", "sentence", "Budget is tight."))
    earlier = [Earlier(1, rfp, facts)]
    assert relate.rules(earlier) == [(1, "p1.1")]
    rows = relate.build_rows(2, notes, relate.candidates(notes, earlier, ()), earlier=earlier,
                             unit_ids=["p1.1", "p1.2"], rule_targets=relate.rules(earlier))
    task = relate.relate_task(rows)
    assert task.count("[d1:p1.1]") == 1 and task.index("RULES") < task.index("[d2:p1.1]")  # once, before the units
    got = relate.parse("d2:p1.1|DISAGREES|d1:p1.1\nd2:p1.2|DISAGREES|d1:p1.1", rows, ("DISAGREES", "NONE"))
    assert got == {"p1.1": ("DISAGREES", [(1, "p1.1")]), "p1.2": ("DISAGREES", [(1, "p1.1")])}
    assert "RULES" not in relate.relate_task(batch())  # no rules, no block
    assert "forbids" in relate.system(playbooks.load("deal-notes").relations)
    assert "BREAKS" in relate.system(playbooks.load("deal-notes").relations) and "BREAKS" in task


def test_a_unit_may_add_a_breaks_line_naming_only_the_rules():
    rule = Candidate("d1:p1.1", 1, "p1.1", "Contact only the named officer.", False)
    other = Candidate("d1:p1.2", 1, "p1.2", "Due June 10.", False)
    rows = [Row("p1.1", "d2:p1.1", "Send our report to their engineer.", (other,), (rule,)),
            Row("p1.2", "d2:p1.2", "Budget is tight.", (), (rule,))]
    text = "d2:p1.1|CONFIRMS|d1:p1.2\nd2:p1.1|BREAKS|d1:p1.1, d1:p1.2\nd2:p1.2|NONE|\nd2:p1.2|BREAKS|\nEND|2"
    assert relate.parse(text, rows, ("CONFIRMS", "NONE")) == {"p1.1": ("CONFIRMS", [(1, "p1.2")]), "p1.2": ("NONE", [])}
    assert relate.parse_breaks(text, rows) == {"p1.1": [(1, "p1.1")]}  # d1:p1.2 is no rule; an empty line names nothing
    assert relate.parse_breaks("p1.1|breaks|D1:P1.1", rows) == {"p1.1": [(1, "p1.1")]}  # any case, short ID
    unit = relate._unit_json(rows[0], ("CONFIRMS", [(1, "p1.2")]), {1: "RFP"}, breaks=[(1, "p1.1")])
    assert unit["kind"] == "CONFIRMS" and unit["breaks"] == [{"doc_id": "RFP", "unit": "p1.1"}]
    assert "breaks" not in relate._unit_json(rows[1], ("NONE", []), {1: "RFP"})


# --- every type of document against every earlier one ----------------------------------------


async def test_an_rfp_is_read_against_an_earlier_call_and_notes_against_both(tmp_path):
    from bidkit import add_call
    bid = new_bid(tmp_path)
    call = await add_call(bid, b"Pat Buyer: Proposals are due June 10, 2026.\n", issue_date="2026-06-01")
    intake.update_document(bid, call.no, confirmed=True, speakers_confirmed=True, speakers=[{"name": "Pat Buyer", "side": "buyer"}])
    rfp = put(bid, RFP_PDF, "RFP.pdf", issue_date="2026-07-01")
    notes = put(bid, b"# Notes\n\nProposals are due June 10, 2026.\n", "n.md", playbook="deal-notes", issue_date="2026-08-14")
    client = ScriptedClient(handler)
    for d in (call, rfp, notes):
        await read(bid, d.no, client)
    doc_id = lambda d: bid.document(d.no).doc_id  # noqa: E731
    got = {d.no: stored_of(bid.layout, bid.document(d.no)).relations()["against"] for d in (call, rfp, notes)}
    assert got == {call.no: [], rfp.no: [doc_id(call)], notes.no: [doc_id(call), doc_id(rfp)]}
    rfp_units = stored_of(bid.layout, bid.document(rfp.no)).relations()["units"]
    assert any(c["doc_id"] == doc_id(call) for u in rfp_units for c in u["candidates"])  # the call was shown to the RFP
    assert process.needs_relate(bid) == []


# --- references to another buyer document, settled in code ---------------------------------


def test_a_held_reference_is_settled_by_a_part_that_starts_with_its_identifier():
    rfp = tagged("RFP", ("p1.h1", "heading", "3.15 Support"), ("p1.h2", "heading", "SECTION L – INSTRUCTIONS"),
                 ("p1.t1r1", "table_row", "ID: K-2 | Need: Faster answers"), ("p1.h3", "heading", "4.1.2 Hosting"),
                 ("p1.1", "sentence", "4.1 is covered in Volume 2."))
    refs = ["Section 3.15", "K-2", "Section L", "Volume 1", "4.1", "Section 9", "L"]
    held = relate.settle_held([{"unit": f"p2.{n}", "text": t, "rule": "absent"} for n, t in enumerate(refs)], [Earlier(1, rfp, [])])
    assert [h.get("settled", "") for h in held] == ["d1:p1.h1", "d1:p1.t1r1", "d1:p1.h2", "", "", "", ""]
    # 4.1 is only in a sentence and inside 4.1.2; a letter alone needs its kind word; Volume 1 names no identifier
    again = relate.settle_held([{**held[0], "settled": "d9:x"}], [])
    assert "settled" not in again[0]  # settled afresh each time, never carried over


def attachments_handler(req):
    """XREF finds two section references in the attachments; RELATE answers NONE for every unit."""
    kind = task_name(req)
    if kind == "XREF":
        out = [f"REF|{ln[1:].partition('] ')[0]}|{ref}|none|section|" for ln in req.document.splitlines()
               for ref in ("Section 3.15", "Section 9") if ref in ln]
        return "\n".join(out) + f"\nEND|{len(out)}\n"
    if kind == "RELATE":
        tokens = [ln[1:].partition("] ")[0] for ln in req.task.splitlines() if ln.startswith("[d")]
        return "".join(f"{t}|NONE|\n" for t in tokens) + f"END|{len(tokens)}\n"
    return "END|0\n"


async def test_a_second_buyer_document_holds_its_references_and_the_rfp_settles_them(tmp_path):
    bid = new_bid(tmp_path)
    rfp = put(bid, b"# 3.15 Support\n\nThe vendor must provide support at all hours.\n", "RFP.md", playbook="rfp",
              issue_date="2026-07-01")
    att = put(bid, b"# Pricing form\n\nPrice the support terms in Section 3.15.\n\nInsurance is set out in Section 9.\n",
              "Attachments.md", playbook="rfp", issue_date="2026-07-01")
    client = ScriptedClient(attachments_handler)
    first = await read(bid, rfp.no, client)
    assert first.relations()["held_refs"] == []  # the first buyer document has nothing to point at
    saved = await read(bid, att.no, client)
    held = {h["text"]: h for h in saved.relations()["held_refs"]}
    heading = next(u for u in first.tagged().anchors.values() if u.text.startswith("3.15"))
    assert held["Section 3.15"]["settled"] == f"d{rfp.no}:{heading.id}" and "settled" not in held["Section 9"]
    [q] = [f for f in saved.facts() if f["category"] == "Q"]
    assert "Section 9" in q["text"] and q["from_held"] is True and saved.report()["xref_conflicts"] == 0
    m = bid.manifest()
    assert not process.holds_section_refs(m, bid.document(rfp.no), playbooks.load("rfp"))
    assert process.holds_section_refs(m, bid.document(att.no), playbooks.load("rfp"))
