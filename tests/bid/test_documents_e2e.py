"""One end-to-end test for each type of document, on a scripted model: read it, relate it to the earlier documents, build the
bid. They replace the single long test of the old code."""

import re

import pytest
from bidkit import CALL, add_call, new_bid, put, reader
from conftest import ScriptedClient, task_name

from fact_extractor.bid import intake
from fact_extractor.bid.build import build
from fact_extractor.bid.stored import stored_of
from fact_extractor.domain.records import recs, text

RFP = b"# RFP\n\nProposals are due June 10, 2026.\n\nVendors must carry insurance.\n"
LABELS = {"due": "D", "insurance": "R", "budget": "BUDGET", "Chase": "ACTION", "fill": "R"}


def handler(relations=None):
    """Label a unit by the first keyword in its line, state it as written, and answer RELATE from `relations`: a map from a
    keyword of the unit to the kind written for it (the first candidate is its target)."""
    relations = relations or {}

    def go(req):
        kind = task_name(req)
        if kind == "RELATE":
            return relate_answer(req, relations)
        if kind not in ("LABEL", "STATE"):
            return "END|0\n"
        ids = [i.strip() for i in req.task.splitlines()[2].split(",")]
        lines = {ln[1:].partition("] ")[0]: ln.partition("] ")[2] for ln in req.document.splitlines() if ln.startswith("[")}
        out = []
        for i in ids:
            label = next((v for k, v in LABELS.items() if k in lines[i]), "-")
            out.append(f"{i}|{label if kind == 'LABEL' else (lines[i] if label != '-' else '-')}")
        return "\n".join(out) + f"\nEND|{len(ids)}\n"

    return go


def relate_answer(req, relations):
    rows, current = [], None
    for ln in req.task.splitlines():
        m = re.match(r"\[(d\d+:[^\]]+)\] (.*)", ln)
        if m:
            current = [m[1], m[2], None]
            rows.append(current)
        elif current and current[2] is None and ln.strip().startswith(">"):
            current[2] = re.search(r"\[(d\d+:[^\]]+)\]", ln)[1]
    out = []
    for token, said, target in rows:
        kind = next((v for k, v in relations.items() if k in said), "NONE")
        out.append(f"{token}|{kind}|{target if kind not in ('NONE', 'ADDS') and target else ''}")
    return "\n".join(out) + f"\nEND|{len(rows)}\n"


async def run_all(bid, relations=None, decisions=None):
    n, failed = await reader(bid, ScriptedClient(handler(relations))).run(decisions)
    assert failed == []
    return n


@pytest.fixture
def bid(tmp_path):
    b = new_bid(tmp_path)
    put(b, RFP, "rfp.md", playbook="rfp", issue_date="2026-05-01")
    return b


def by_text(facts, part):
    return next(f for f in facts if part in text(f, "text"))


async def test_an_rfp_gives_level_1_facts_that_anyone_may_see(bid):
    await run_all(bid)
    facts = build(bid)
    assert {f["category"] for f in facts} == {"D", "R"}
    assert all(f["level"] == 1 and f["doc_no"] == 1 and f["playbook"] == "rfp" for f in facts)
    assert all(c["visibility"] == "external" and c["level"] == 1 for f in facts for c in recs(f, "citations"))
    assert bid.document(1).status == "extracted"


async def test_a_change_addendum_replaces_what_it_says_and_the_ladder_keeps_the_record(bid):
    put(bid, b"# Addendum 1\n\nProposals are now due June 24, 2026.\n", "add1.md", playbook="change-addendum",
        issue_date="2026-05-20", issue_number=1)
    await run_all(bid, {"due": "REPLACES"})
    facts = build(bid)
    old, new = by_text(facts, "June 10"), by_text(facts, "June 24")
    assert "replaced" in old["flags"] and old["replaced_by"] == new["fact_id"] and "replaced" not in new["flags"]
    assert [r["kind"] for r in recs(new, "relations")] == ["REPLACES"]
    assert stored_of(bid.layout, bid.document(2)).relations()["against"] == ["rfp"]


async def test_a_qa_addendum_answers_and_both_facts_stay_in_force(bid):
    put(bid, b"# Questions\n\nQuestion 4: is insurance needed? Answer: insurance is required for all vendors.\n", "qa.md",
        playbook="qa-addendum", issue_date="2026-05-15", issue_number=1)
    await run_all(bid, {"insurance is required": "CLARIFIES"})
    facts = build(bid)
    assert not any("replaced" in f["flags"] for f in facts)
    answer = by_text(facts, "required for all vendors")
    assert [r["kind"] for r in recs(answer, "relations")] == ["CLARIFIES"] and answer["level"] == 1


async def test_a_reissued_rfp_carries_what_did_not_change(tmp_path, bid):
    v2 = b"# RFP\n\nProposals are due June 17, 2026.\n\nVendors must carry insurance.\n"
    put(bid, v2, "rfp2.md", playbook="reissued-rfp", issue_date="2026-05-20", previous="rfp")
    await run_all(bid)
    stored = stored_of(bid.layout, bid.document(2))
    assert len(stored.alignment()["facts"]) == 1  # the insurance fact aligns; the due date is relabelled
    facts = build(bid)
    assert [f["doc_id"] for f in facts if "insurance" in f["text"]] == ["rfp2"]  # the carried fact lives on in v2
    old_date = by_text(facts, "June 10")
    assert "replaced" in old_date["flags"] and old_date["stale"] == "not in the reissued RFP"


async def test_a_call_carries_the_level_of_who_spoke(bid):
    d = await add_call(bid, CALL, issue_date="2026-08-12")
    intake.update_document(bid, d.no, speakers=[{"name": "Dana Pike", "side": "buyer"}, {"name": "Tom Okafor", "side": "ours"},
                                              {"name": "+1 845-555-0142", "side": "unknown"}], speakers_confirmed=True,
                           confirmed=True)
    assert intake.ready(bid.document(d.no)) == []
    await run_all(bid, {"budget is fixed": "NONE"})
    facts = [f for f in build(bid) if f["doc_no"] == d.no]
    assert facts and {f["level"] for f in facts} <= {2, 3}
    assert any(f["level"] == 2 for f in facts) and any(f["level"] == 3 for f in facts)


async def test_deal_notes_are_level_4_and_never_replace_a_buyer_fact(bid):
    put(bid, b"# Notes\n\nWe think proposals are due June 12 on our calendar.\n", "notes.md", playbook="deal-notes",
        issue_date="2026-05-25")
    await run_all(bid, {"due": "DISAGREES"})
    facts = build(bid)
    assert by_text(facts, "June 12")["level"] == 4 and "replaced" not in by_text(facts, "June 10")["flags"]
    conflicts = [c for c in _conflicts(bid) if c["reason"] == "levels disagree"]
    assert conflicts and all(c["origin"] == "ladder" for c in conflicts)


async def test_a_fill_in_template_is_a_buyer_document_of_level_1(tmp_path):
    b = new_bid(tmp_path)
    put(b, b"# Form A\n\nPlease fill in the vendor's name.\n", "form.md", playbook="fill-in-template", issue_date="2026-05-01")
    await run_all(b)
    facts = build(b)
    assert facts and all(f["level"] == 1 and f["playbook"] == "fill-in-template" for f in facts)


def _conflicts(bid):
    import json

    return json.loads(bid.paths.conflicts.read_text())

