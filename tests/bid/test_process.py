"""Reading one document of a bid (bid/process.py): notes, a call with its speakers, reuse and failure."""

import json

import pytest
from bidkit import CALL, FAST, NOTES, RULES, add_call, label_handler, new_bid, pdf, put, read, reader
from conftest import ScriptedClient, task_name

from fact_extractor import playbooks
from fact_extractor.bid import intake
from fact_extractor.bid.stored import stored_of
from fact_extractor.store import read_json


@pytest.fixture
def bid(tmp_path):
    return new_bid(tmp_path, "Ulster County actuarial")


async def test_notes_are_level_4(bid):
    d = put(bid, NOTES, "deal.md", playbook="deal-notes", issue_date="2026-08-14")
    steps = []
    client = ScriptedClient(label_handler(RULES))
    saved = await read(bid, d.no, client, on_step=steps.append)
    facts = saved.facts()
    assert {f["category"]: f["level"] for f in facts} == {"BUDGET": 4, "ACTION": 4}
    assert all(f["playbook"] == "deal-notes" for f in facts)
    meta = json.loads(saved.paths.meta.read_text())
    assert meta["playbook"] == "deal-notes@1" and meta["source_name"] == "deal.md"
    assert saved.tagged() is not None
    got = bid.document(d.no)
    assert got.status == "extracted" and got.result == saved.paths.folder.name
    assert [(e.no, e.step, e.status) for e in steps if e.step == "extract"][-1] == (1, "extract", "done")
    assert FAST.votes == 3 and {r.system for r in client.requests if task_name(r) == "LABEL"} == {playbooks.load("deal-notes").system()}


async def test_deal_notes_in_a_pdf_are_read_as_a_pdf(bid):
    d = put(bid, pdf("Deal notes", "Their budget is 90,000 dollars.", "Chase the reference."), "deal.pdf",
            playbook="deal-notes", issue_date="2026-08-14")
    client = ScriptedClient(label_handler(RULES))
    saved = await read(bid, d.no, client)
    assert "%PDF" not in "".join(r.document for r in client.requests)
    assert {f["category"]: f["level"] for f in saved.facts()} == {"BUDGET": 4, "ACTION": 4}


async def test_a_stored_result_is_reused_without_a_model_call(bid):
    d = put(bid, NOTES, "deal.md", playbook="deal-notes", issue_date="2026-08-14")
    first = await read(bid, d.no, ScriptedClient(label_handler(RULES)))
    again = ScriptedClient(lambda r: pytest.fail("a model call"))
    second = await read(bid, d.no, again)
    assert second.paths.folder == first.paths.folder and again.requests == []


async def test_a_split_result_is_stored_under_its_own_version_and_is_not_taken_for_a_joined_one(bid):
    d = put(bid, NOTES, "deal.md", playbook="deal-notes", issue_date="2026-08-14")
    joined = await read(bid, d.no, ScriptedClient(label_handler(RULES)))
    again = ScriptedClient(label_handler(RULES))
    split = await read(bid, d.no, again, layers="split")  # not found under the joined version: read again
    assert again.requests and split.paths.folder != joined.paths.folder
    versions = {r["version"] for r in read_json(bid.layout.index)["results"] if r["doc_id"] == d.doc_id}
    assert versions == {"x-9/deal-notes@1", "x-9+split/deal-notes@1"}
    reused = ScriptedClient(lambda r: pytest.fail("a model call"))
    assert (await read(bid, d.no, reused, layers="split")).paths.folder == split.paths.folder


async def test_not_ready_and_failures(bid):
    d = intake.add_document(bid, NOTES, "deal.md")
    with pytest.raises(ValueError, match="type not confirmed"):
        await reader(bid, ScriptedClient(lambda r: "x")).extract(d.no)
    intake.update_document(bid, d.no, playbook="deal-notes", confirmed=True, issue_date="2026-08-14")
    with pytest.raises(RuntimeError):
        await reader(bid, ScriptedClient(lambda r: (_ for _ in ()).throw(RuntimeError("boom")))).extract(d.no)
    got = bid.document(d.no)
    assert got.status == "failed" and "boom" in got.error and got.result == ""


async def test_a_call_gets_levels_from_the_side_of_its_units(bid):
    d = await add_call(bid, CALL)
    assert d.issue_date == "2026-08-12"
    names = [s.name for s in d.speakers]
    assert names == ["Dana Pike", "Tom Okafor", "+1 845-555-0142"]
    intake.update_document(bid, d.no, confirmed=True)
    assert intake.ready(bid.document(d.no)) == ["speakers not confirmed", "a speaker has no side"]
    intake.update_document(bid, d.no, speakers=[
        {"name": "Dana Pike", "side": "buyer"}, {"id": "Tom Okafor", "side": "ours"}, {"name": "+1 845-555-0142", "side": "unknown"}],
        speakers_confirmed=True)
    with pytest.raises(ValueError):
        intake.update_document(bid, d.no, speakers=[{"name": "Dana Pike", "side": "them"}])
    saved = await read(bid, d.no, ScriptedClient(label_handler(RULES)))

    def said(words):
        return next(f for f in saved.facts() if words in f["source_text"])

    buyer = said("The budget is fixed at 90,000 dollars.")
    ours_with_buyer = said("discount")
    unknown = said("Maybe the budget grows.")
    assert buyer["level"] == 2 and "both-sides" not in buyer["flags"]
    assert ours_with_buyer["level"] == 2 and "both-sides" in ours_with_buyer["flags"]
    assert ours_with_buyer["text"] == ours_with_buyer["source_text"] and ours_with_buyer["text_from"] == "rfp"
    assert {c["side"] for c in ours_with_buyer["citations"]} == {"ours", "buyer"}
    assert unknown["level"] == 3 and "unclear" in unknown["flags"]
    assert buyer["said_by"] == "Dana Pike" and unknown["said_by"] == "+1 845-555-0142"  # written at reading time
    assert "said_by" not in ours_with_buyer  # units of two speakers: no one said it
    units_json = json.loads(saved.paths.units.read_text())
    assert {u["side"] for u in units_json} == {"", "buyer", "ours", "unknown"}  # "": the header, which no one speaks


async def test_another_party_gives_level_3_without_unclear_and_its_units_name_its_organisation(bid):
    header = b"Attendees:\n  Dana Pike - Fenwick Advisory, Principal (the buyer's advisor)\n  Tom Okafor - Halvard, Bid Manager\n\n"
    d = await add_call(bid, header + CALL)
    # the organisation comes from the model's answer about sides, which reads the attendee list
    intake.set_speaker_model(bid, d.no, {"Dana Pike": {"side": "other", "organisation": "Fenwick Advisory", "acts_for": "", "reason": ""}})
    intake.update_document(bid, d.no, confirmed=True, speakers_confirmed=True, speakers=[
        {"name": "Dana Pike", "side": "other"}, {"name": "Tom Okafor", "side": "ours"}, {"name": "+1 845-555-0142", "side": "other"}])
    assert intake.ready(bid.document(d.no)) == []
    saved = await read(bid, d.no, ScriptedClient(label_handler(RULES)))
    budget = next(f for f in saved.facts() if "The budget is fixed at 90,000 dollars." in f["source_text"])
    assert budget["level"] == 3 and "unclear" not in budget["flags"]
    assert [(c["speaker"], c["side"]) for c in budget["citations"]] == [("Dana Pike (Fenwick Advisory)", "other")]
    assert budget["said_by"] == "Dana Pike (Fenwick Advisory)"  # exactly as the unit carries it
    phone = next(f for f in saved.facts() if "Maybe the budget grows." in f["source_text"])
    assert phone["level"] == 3 and "unclear" not in phone["flags"] and phone["citations"][0]["speaker"] == "+1 845-555-0142"
    assert stored_of(bid.layout, bid.document(d.no)) is not None


async def test_a_bid_reads_its_pictures_before_labelling_and_reports_them(bid, tmp_path):
    import io

    import docx
    import pymupdf
    from docx.shared import Cm

    from fact_extractor.extract.pictures import PictureReader
    from fact_extractor.llm import Scripted

    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 300, 150), False)
    pix.set_rect(pix.irect, (20, 100, 160))
    word = docx.Document()
    word.add_paragraph("Their budget is 90,000 dollars.")
    word.add_picture(io.BytesIO(bytes(pix.tobytes("png"))), width=Cm(8))
    data = io.BytesIO()
    word.save(data)
    d = put(bid, data.getvalue(), "deal.docx", playbook="deal-notes", issue_date="2026-08-14")
    reading = json.dumps({"kind": "chart", "carries_information": True, "title": "Spend by year",
                          "lines": ["2025: 40,000 dollars", "2026: 50,000 dollars"]})
    client, pictures = ScriptedClient(label_handler(RULES)), Scripted(readings=[reading])
    steps = []
    saved = await read(bid, d.no, client, pictures=PictureReader(pictures, bid.layout), on_step=steps.append)
    label_docs = {r.document for r in client.requests if task_name(r) == "LABEL"}
    assert all("[p1.f1] (picture, chart: Spend by year)\n[p1.f1.1] 2025: 40,000 dollars\n" in doc for doc in label_docs)
    tagged = saved.tagged()
    assert tagged is not None and tagged.anchors["p1.f1.2"].kind == "reading"
    report = json.loads(saved.paths.report.read_text())
    assert report["pictures"]["read"] == 1 and report["pictures"]["failed"] == []
    assert any(e.step == "cut" and e.status == "done" and "1 pictures (1 read, 0 reused)" in e.detail for e in steps)
