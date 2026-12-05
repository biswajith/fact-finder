"""Putting documents into a bid (bid/intake.py): adding, what the user may change, removing, speakers' proposals, readiness."""

import re

import pytest
from bidkit import new_bid, pdf

from fact_extractor.bid import intake
from fact_extractor.bid.manifest import BidDocument, Speaker
from fact_extractor.store import content_hash


@pytest.fixture
def bid(tmp_path):
    return new_bid(tmp_path, "Ulster County actuarial")


def doc_of(**fields) -> BidDocument:
    return BidDocument(1, "d", "1_d.pdf", "d.pdf", "sha", **fields)


def test_add_stores_the_file_and_proposes(bid):
    data = pdf("ADDENDUM NO. 2", "Issued 2026-08-01")
    d = intake.add_document(bid, data, "Addendum 2.pdf")
    assert (d.no, d.doc_id, d.pages, d.status, d.confirmed) == (1, "Addendum 2", 1, "uploaded", False)
    assert bid.paths.file(d.file).read_bytes() == data and d.file == "1_Addendum_2.pdf"
    assert d.proposed["playbook"] == "change-addendum" and d.playbook == "change-addendum"
    assert (d.issue_number, d.issue_date, d.sha256) == (2, "2026-08-01", content_hash(data))
    assert d.speakers == [] and d.result == "" and d.previous is None
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", d.added_at) and bid.document(d.no).added_at == d.added_at


def test_doc_ids_are_unique_and_the_same_file_twice_is_refused(bid):
    a = intake.add_document(bid, b"# One\n\nText.\n", "notes.md")
    b = intake.add_document(bid, b"# Two\n\nText.\n", "notes.md")
    c = intake.add_document(bid, b"# Three\n\nText.\n", "notes.txt")
    assert [a.doc_id, b.doc_id, c.doc_id] == ["notes", "notes-2", "notes-3"] and (b.no, c.no) == (2, 3)
    with pytest.raises(ValueError, match="this file is already in the bid"):
        intake.add_document(bid, b"# One\n\nText.\n", "other.md")
    assert len(bid.manifest().documents) == 3


def test_update_validates(bid):
    a = intake.add_document(bid, b"# One\n\nText.\n", "a.md")
    b = intake.add_document(bid, b"# Two\n\nText.\n", "b.md")
    for bad in ({"playbook": "nope"}, {"issue_date": "08/01/2026"}, {"issue_date": "2026-13-01"}, {"issue_number": "x"},
                {"issue_number": True}, {"doc_id": "b"}, {"doc_id": " "}, {"previous": "ghost"}, {"colour": 1}):
        with pytest.raises(ValueError):
            intake.update_document(bid, a.no, **bad)
    d = intake.update_document(bid, a.no, issue_date="2026-08-01", issue_number="3", doc_id="first", confirmed=True)
    assert (d.issue_date, d.issue_number, d.doc_id, d.status) == ("2026-08-01", 3, "first", "confirmed")
    assert intake.update_document(bid, a.no, issue_date=None).issue_date is None
    assert intake.update_document(bid, b.no, previous="first").previous == "first"


def test_remove_only_before_extraction(bid):
    d = intake.add_document(bid, b"# One\n\nText.\n", "a.md")
    intake.remove_document(bid, d.no)
    assert bid.manifest().documents == [] and not bid.paths.file(d.file).exists()
    d = intake.add_document(bid, b"# One\n\nText.\n", "a.md")

    def extracted(_m, x):
        x.status, x.result = "extracted", "a/run_1"

    bid.change(d.no, extracted)
    with pytest.raises(ValueError):
        intake.remove_document(bid, d.no)
    with pytest.raises(ValueError):
        intake.update_document(bid, d.no, playbook="deal-notes")
    with pytest.raises(ValueError):
        intake.update_document(bid, d.no, doc_id="z")


# --- speakers and readiness --------------------------------------------------------------


def test_speaker_proposals_team_list_beats_b_fact():
    info = {"speakers": [{"id": "1", "name": "Tom Okafor"}, {"id": "2", "name": "Dana Pike"}, {"id": "3", "name": "Raj Mehta"},
                         {"id": "5", "name": "+1 845-555-0142"}]}
    got = intake.propose_speakers(info, [{"name": "Tom Okafor"}, {"name": "Dana Pike"}], ["Questions go to Dana Pike, Purchasing."])
    assert [(s.id, s.proposed, s.why) for s in got] == [
        ("1", "ours", "team list"), ("2", "ours", "team list"), ("3", "unknown", "none"), ("5", "unknown", "none")]
    got = intake.propose_speakers(info, [], ["Contact: Raj Mehta, Purchasing"])
    assert (got[2].proposed, got[2].why) == ("buyer", "B fact")


def test_ready_lists_what_is_missing():
    assert intake.ready(doc_of(confirmed=False, playbook="rfp")) == ["type not confirmed"]
    assert intake.ready(doc_of(confirmed=True, playbook="rfp")) == []
    assert intake.ready(doc_of(confirmed=True, playbook="change-addendum")) == ["issue date missing", "issue number missing"]
    assert intake.ready(doc_of(confirmed=True, playbook="reissued-rfp")) == ["previous version not chosen"]
    assert intake.ready(doc_of(confirmed=True, playbook="deal-notes")) == ["issue date missing"]
    call = doc_of(confirmed=True, playbook="call-transcript", issue_date="2026-08-01", speakers=[])
    assert intake.ready(call) == ["speakers not read yet"]
    call.voices, call.speakers = {"p1.1": "Ann"}, [Speaker("a", "a", side=""), Speaker("b", "b", side="unknown")]
    assert intake.ready(call) == ["speakers not confirmed", "a speaker has no side"]
    call.speakers, call.speakers_confirmed = [Speaker("a", "a", side="buyer"), Speaker("b", "b", side="unknown")], True
    assert intake.ready(call) == []
