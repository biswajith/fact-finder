"""The changes (C1, C2, ...) a write-up or table can cite: a team value a later document disputes says which document, and a
team value a document's choice retired is listed as set by that document. Built through the real ledger; no model."""

from teamkit import LATER, REASON, award

from fact_extractor.summaries.fingerprint import changes


def _award_facts(k):
    return [f for f in k.ledger.state().facts if f.get("key") == "award.date"]


def test_a_team_value_under_review_says_which_document_disputes_it(tmp_path, monkeypatch):
    k = award(tmp_path, monkeypatch)
    state = k.ledger.state()
    [c] = changes(state, _award_facts(k))
    assert (c.kind, c.now, c.was, c.document) == ("value", "2027-01-02", "2027-01-08", "")
    assert c.reason == f"{REASON}; under review against Addendum 1"


def test_a_team_value_a_document_retired_is_a_change_set_by_that_document(tmp_path, monkeypatch):
    k = award(tmp_path, monkeypatch, **LATER)
    k.at("2026-12-07T10:00:05Z").ledger.apply_documents()
    state = k.ledger.state()
    [conflict] = state.conflicts
    [c] = changes(state, _award_facts(k))
    assert (c.kind, c.now, c.was, c.document, c.conflict) == ("value", "2027-01-22", "2027-01-02", "Addendum 1", conflict["title"].strip())
    assert c.by.startswith("set by Addendum 1")
    assert c.fact_ids == ("f_RFP_p1.1", "f_ADD_p1.4")


def test_a_retired_value_no_fact_of_the_section_states_is_left_out(tmp_path, monkeypatch):
    k = award(tmp_path, monkeypatch, **LATER)
    k.at("2026-12-07T10:00:05Z").ledger.apply_documents()
    state = k.ledger.state()
    assert [c for c in changes(state, []) if c.kind == "value"] == []
