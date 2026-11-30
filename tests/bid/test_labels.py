"""Short document labels (bid/labels.py): the default from the kind of document, unique, editable, and named in conflicts."""

import pytest
from bidkit import new_bid

from fact_extractor.bid import intake, labels
from fact_extractor.bid.manifest import BidDocument


@pytest.fixture
def bid(tmp_path):
    return new_bid(tmp_path, "Ulster County actuarial")


def doc(playbook, file_name="x.pdf", number=None, date=None, no=1) -> BidDocument:
    return BidDocument(no, "x", "1_x.pdf", file_name, "sha", playbook=playbook, issue_number=number, issue_date=date)


@pytest.mark.parametrize("d,want", [
    (doc("rfp"), "RFP"),
    (doc("reissued-rfp"), "RFP reissue"),
    (doc("change-addendum", number=2), "Addendum 2"),
    (doc("qa-addendum", number=3), "Addendum 3"),
    (doc("change-addendum"), "Addendum"),
    (doc("call-transcript", date="2027-05-07"), "Call 7 May"),
    (doc("call-transcript"), "Call"),
    (doc("deal-notes"), "Deal notes"),
    (doc("fill-in-template", "Attachment_C - Price form.xlsx"), "Attachment C - Price form"),
])
def test_the_label_comes_from_the_kind(d, want):
    assert labels.base_label(d) == want


def test_a_long_file_name_is_cut():
    got = labels.base_label(doc("fill-in-template", "A very long attachment name that goes on and on.xlsx"))
    assert len(got) <= 28 and got.endswith("…")


def test_labels_are_unique():
    a, b = doc("rfp", no=1), doc("rfp", no=2)
    a.label = "RFP"
    assert labels.default_label(b, [a, b]) == "RFP 2"


def test_a_bid_from_before_labels_gets_them_when_read(bid):
    d = intake.add_document(bid, b"# Notes\n\nText.\n", "deal.md")
    intake.update_document(bid, d.no, playbook="deal-notes")
    raw = bid.manifest().to_json()
    for x in raw["documents"]:
        del x["label"]
    bid.paths.manifest.write_text(__import__("json").dumps(raw), encoding="utf-8")
    assert bid.manifest().find(d.no).label == "Deal notes"


def test_add_proposes_a_label_and_the_user_may_change_it(bid):
    a = intake.add_document(bid, b"# One\n\nText.\n", "notes.md")
    b = intake.add_document(bid, b"# Two\n\nText.\n", "other.md")
    assert (a.label, b.label) == ("RFP", "RFP 2")  # two files the rules take for an RFP
    assert intake.update_document(bid, 1, label="  Capture   notes ").label == "Capture notes"
    with pytest.raises(ValueError, match="already has|another document"):
        intake.update_document(bid, 2, label="Capture notes")
    with pytest.raises(ValueError, match="empty"):
        intake.update_document(bid, 2, label=" ")
    with pytest.raises(ValueError, match="at most"):
        intake.update_document(bid, 2, label="x" * 41)


def test_a_proposed_label_follows_the_type_a_chosen_one_does_not(bid):
    a = intake.add_document(bid, b"# One\n\nText.\n", "notes.md")
    assert a.label == "RFP"
    assert intake.update_document(bid, 1, playbook="deal-notes").label == "Deal notes"
    intake.update_document(bid, 1, label="Mine")
    assert intake.update_document(bid, 1, playbook="rfp").label == "Mine"


def test_a_label_made_unique_by_a_number_is_still_a_proposed_one():
    a = doc("rfp", no=1)
    a.label = "RFP 2"
    assert labels.is_default(a, [a])
    a.label = "Capture call"
    assert not labels.is_default(a, [a])
