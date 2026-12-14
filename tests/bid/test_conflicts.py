"""The one conflict model: every origin makes a conflict with a stable ID and options that carry their changes."""

import pytest

from fact_extractor.bid import conflicts as C
from fact_extractor.bid.keys import key_conflict
from fact_extractor.bid.ladder import apply as apply_ladder
from fact_extractor.bid.manifest import BidDocument
from fact_extractor.bid.pairs import conflict_for
from fact_extractor.domain.facts import Conflict
from fact_extractor.ledger import consistency
from fact_extractor.ledger.replay import replay

OLD = {"fact_id": "f_old", "doc_id": "RFP", "category": "D", "text": "Bids due June 10", "flags": [], "level": 1,
       "note": "", "citations": [{"id": "p1.1", "page": 1, "page_label": "1", "section": "S", "text": "x"}]}
NEW = {**OLD, "fact_id": "f_new", "doc_id": "ADD1", "text": "Bids due June 24"}


@pytest.mark.parametrize("origin,fact_origin,held", [("check", "CHECK", False), ("check", "CHECK,XREF", False),
                                                      ("xref", "XREF", False), ("relate", "XREF", True)])
def test_a_contradiction_fact_makes_a_source_conflict_with_its_own_id(origin, fact_origin, held):
    q = {**OLD, "fact_id": "f_q", "category": "Q", "origin": fact_origin, **({"from_held": True} if held else {})}
    c = C.source_conflict(q, ["f_a"])
    assert (c.origin, c.id, c.kind, c.fact_ids) == (origin, "q:f_q", "source", ("f_q", "f_a"))
    assert c == C.source_conflict(q, ["f_a"])


def test_a_contradiction_with_sides_has_an_option_for_each_side_named_by_no_place_and_an_older_one_keeps_one_for_each_place():
    cites = [{"id": "p1.1", "page": 1, "page_label": "1", "section": "S", "text": "x"},
             {"id": "p2.1", "page": 2, "page_label": "2", "section": "T", "text": "y"}]
    older = {**OLD, "fact_id": "f_q", "category": "Q", "origin": "CHECK", "citations": cites}
    assert [(o.label, o.citation["id"] if o.citation else None) for o in C.source_conflict(older, []).options] == [
        ("Page 1: S", "p1.1"), ("Page 2: T", "p2.1"), ("Ask the buyer", None)]
    sided = {**older, "sides": [{"text": "Due 1 June", "ids": ["p1.1"]}, {"text": "Due 15 June", "ids": ["p2.1"]}]}
    opts = C.source_conflict(sided, []).options
    assert [(o.label, o.text, o.citation, o.changes, o.question) for o in opts] == [
        ("Due 1 June", "Due 1 June", None, (), False), ("Due 15 June", "Due 15 June", None, (), False), ("Ask the buyer", "", None, (), True)]


def test_the_ladder_makes_stable_conflicts_whose_options_carry_changes():
    docs = [BidDocument(1, "RFP", "f", "f", "a", playbook="rfp", issue_date="2026-05-01"),
            BidDocument(2, "CALL", "f", "f", "b", playbook="call-transcript", issue_date="2026-05-02")]
    call = {**NEW, "doc_id": "CALL", "level": 2, "citations": [{"id": "p1.1", "side": "buyer"}]}
    rel = {"CALL": {"units": [{"unit": "p1.1", "kind": "DISAGREES", "targets": [{"doc_id": "RFP", "unit": "p1.1"}]}]}}
    one = apply_ladder(docs, {"RFP": [OLD], "CALL": [call]}, rel)
    two = apply_ladder(docs, {"RFP": [OLD], "CALL": [call]}, rel)
    (c,) = one.conflicts
    assert (c.origin, c.reason) == ("ladder", "levels disagree") and c.id == two.conflicts[0].id and c.id.startswith("d:")
    assert [bool(o.changes) for o in c.options] == [False, True, False] and c.options[2].question
    assert c.options[1].changes[0]["fields"]["flags"] == ["replaced"]


def test_a_pair_makes_an_old_value_conflict_with_an_edit_that_does_what_it_says():
    c = conflict_for("old value", OLD, NEW, replaced_text="Bids due June 10")
    assert (c.origin, c.reason) == ("pair", "old value elsewhere") and c.id.startswith("d:")
    assert c.id == conflict_for("old value", OLD, NEW, replaced_text="Bids due June 10").id
    update = c.options[0]
    assert update.label == "Update to June 24" and update.changes[0]["fields"]["text"] == "Bids due June 24"
    assert [bool(o.changes) for o in c.options] == [True, True, False]
    assert conflict_for("depends", OLD, NEW).options[1].changes[0]["fields"]["flags"] == ["unclear"]


def test_a_key_that_two_buyer_sources_disagree_on_makes_a_key_conflict():
    value = {"key": "module.users", "thing": "Module", "attribute": "Users", "value": "40", "status": "needs_review",
             "reason": "r", "fact_ids": ["f_a"], "other": [{"value": "60", "fact_ids": ["f_b"], "why": "open"}]}
    c = key_conflict(value)
    assert c is not None and c.origin == "key" and c.id == key_conflict(value).id and c.fact_ids == ("f_a", "f_b")
    assert [o.changes[0]["value"] for o in c.options[:2]] == ["40", "60"] and not c.options[2].changes
    assert key_conflict({**value, "status": ""}) is None


async def test_the_add_check_makes_a_consistency_conflict_with_changes_on_two_options():
    options = consistency.options_for(NEW, OLD, "added")
    assert [len(o["changes"]) for o in options] == [1, 1, 0]
    c = C.raised_conflict("consistency", "k_00000001", "t", description="d", fact_ids=["f_old", "f_new"],
                          options=[C.option_from_json(o) for o in options])
    assert (c.origin, c.id, c.kind) == ("consistency", "k_00000001", "raised") and c.options[1].changes[0]["op"] == "delete"


def test_a_raised_conflict_keeps_the_id_of_its_log_entry_and_shows_with_its_origin():
    log = [{"id": "c_1", "at": "t", "source": "chat", "op": "raise", "fact_id": None, "reason": "", "conflict_id": "k_1",
            "target": None, "fields": {"title": "t", "description": "d", "fact_ids": ["f_old"],
                                       "options": [{"label": "A", "changes": []}, {"label": "B", "changes": []}]}},
           {"id": "c_2", "at": "t", "source": "ui", "op": "raise", "fact_id": None, "reason": "", "conflict_id": "k_2",
            "target": None, "fields": {"origin": "consistency", "title": "t", "description": "d", "fact_ids": ["f_old"],
                                       "options": [{"label": "A", "changes": []}, {"label": "B", "changes": []}]}}]
    state = replay([OLD], log)
    assert {c["id"]: c["origin"] for c in state.conflicts} == {"k_1": "raised", "k_2": "consistency"}


def test_a_conflict_round_trips_through_its_stored_shape():
    c = conflict_for("depends", OLD, NEW)
    back = C.document_from_json(C.conflict_json(c))
    assert isinstance(back, Conflict) and back == c
