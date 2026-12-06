"""The order documents were issued in (bid/order.py) and the level of a fact (bid/levels.py)."""

from fact_extractor import playbooks
from fact_extractor.bid.levels import BUYER_ADVISER, level_of, show_speaker, with_said_by
from fact_extractor.bid.manifest import BidDocument, Manifest
from fact_extractor.bid.order import issue_order


def doc(no, playbook, date=None, number=None):
    return BidDocument(no, f"d{no}", f"{no}.pdf", f"{no}.pdf", f"sha{no}", playbook=playbook, issue_date=date, issue_number=number)


def manifest(*docs):
    return Manifest("b", "b", "b", documents=list(docs))


def test_an_addendum_uploaded_first_still_sorts_after_the_rfp():
    m = manifest(doc(1, "change-addendum", "2026-08-01", 1), doc(2, "rfp", "2026-07-20"))
    assert [d.no for d in issue_order(m)] == [2, 1]


def test_addendum_3_dated_before_addendum_2_still_applies_after_it():
    m = manifest(
        doc(1, "rfp", "2026-07-01"), doc(2, "change-addendum", "2026-08-10", 3), doc(3, "change-addendum", "2026-08-15", 2),
        doc(4, "call-transcript", "2026-08-12"),
    )
    assert [d.no for d in issue_order(m)] == [1, 3, 4, 2]  # the call keeps its place between the two slots
    assert m.numbers() == {"d1": 1, "d2": 2, "d3": 3, "d4": 4}


def test_undated_documents():
    m = manifest(doc(1, "deal-notes"), doc(2, "rfp"), doc(3, "rfp", "2026-07-01"))
    assert [d.no for d in issue_order(m)] == [2, 3, 1]


def test_level_of_the_ours_only_fact_is_3():
    pb = playbooks.load("call-transcript")
    assert level_of(pb, ["ours"]) == (3, [])
    assert level_of(pb, ["unknown", "ours"]) == (3, [])
    assert level_of(pb, ["unknown", "buyer"]) == (2, [])
    assert level_of(pb, ["unknown"]) == (3, ["unclear"])
    assert level_of(playbooks.load("rfp"), []) == (1, [])


def test_a_buyers_adviser_counts_as_the_buyer():
    """An `other` speaker who acts for the buyer writes `other-buyer` on their units: level 2, and with
    our side's units the fact has both sides. Another party who acts for no one stays level 3."""
    pb = playbooks.load("call-transcript")
    assert level_of(pb, [BUYER_ADVISER]) == (2, [])
    assert level_of(pb, [BUYER_ADVISER, "ours"]) == (2, ["both-sides"])
    assert level_of(pb, ["other"]) == (3, [])


def cited(*speakers):
    return {"text": "Does Caldera run win-theme sessions today?", "citations": [{"speaker": s} for s in speakers]}


def test_said_by_is_the_one_speaker_of_every_cited_unit_as_the_unit_carries_it():
    assert with_said_by(cited("Dana Pike (Fenwick)", "Dana Pike (Fenwick)"))["said_by"] == "Dana Pike (Fenwick)"
    assert "said_by" not in with_said_by(cited("Dana Pike", "Tom Okafor"))
    assert "said_by" not in with_said_by(cited("Dana Pike", ""))
    assert "said_by" not in with_said_by(cited(""))


def test_the_speaker_goes_in_front_of_the_statement_unless_it_is_there_or_not_recorded():
    assert show_speaker({"text": "Does Caldera run it?", "said_by": "Marcus Bell"})["text"] == "Marcus Bell: Does Caldera run it?"
    same = {"text": "Marcus Bell: Does Caldera run it?", "said_by": "Marcus Bell"}
    assert show_speaker(same)["text"] == "Marcus Bell: Does Caldera run it?"
    assert show_speaker({"text": "Does Caldera run it?"})["text"] == "Does Caldera run it?"
