"""The bid record both chats read (`chat/bidrecord.py`): the Durham golden bid as it is, and built bids for the parts it lacks
(a typed due date, a team, a customer, a due date from the team or from internal notes). No model is called."""

import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fixtures" / "golden"))
import load  # noqa: E402
from homekit import keyed  # noqa: E402
from ledger_kit import cite, fact, make_bid  # noqa: E402

from fact_extractor.bid.build import build  # noqa: E402
from fact_extractor.bid.manifest import Bid  # noqa: E402
from fact_extractor.chat.bidrecord import bid_due, bid_record, counts, switch_due  # noqa: E402
from fact_extractor.domain.records import text  # noqa: E402
from fact_extractor.ledger import BadRequest, Ledger  # noqa: E402
from fact_extractor.llm import Scripted  # noqa: E402
from fact_extractor.matrix import MatrixService  # noqa: E402
from fact_extractor.outline.stored import store_outline  # noqa: E402
from fact_extractor.store import Layout  # noqa: E402

TODAY = date(2026, 12, 9)


def record(ledger, **kw):
    return bid_record(ledger, MatrixService(Scripted()), today=TODAY, **kw)


@pytest.fixture(scope="module")
def durham(tmp_path_factory):
    bid = Bid(Layout(load.new_runs_copy(tmp_path_factory.mktemp("durham"))), "durham")
    build(bid)
    return Ledger(bid)


def test_durham_has_documents_facts_and_no_typed_due_team_or_customer(durham):
    got = record(durham)
    assert (got["id"], got["today"], got["status"]) == ("durham", "2026-12-09", "ready")
    assert got["customer"] == "" and got["team"] == [] and got["name"]
    assert len(got["documents"]) == len(durham.bid.manifest().documents) > 0
    for row, d in zip(got["documents"], durham.bid.manifest().documents):
        assert (row["no"], row["file"], row["type"], row["pages"]) == (d.no, d.file_name, d.playbook, d.pages)
    assert sum(r["facts"] for r in got["documents"]) == len(durham.state().visible())
    assert got["due"] is None or got["due"]["source"] != "details"


def test_durham_progress_has_no_card_written_and_no_matrix_or_outline(durham):
    p = record(durham)["progress"]
    assert p["matrix_drafted"] is False and p["latest_outline"] is None
    assert p["cards"]["stale"] == [] and "Key dates" in p["cards"]["not_made"] and len(p["cards"]["not_made"]) == 8
    assert {k: p[k] for k in ("open_conflicts", "values_to_review")} == counts(durham.state())


def test_today_is_the_given_date_or_the_local_one(durham):
    assert record(durham)["today"] == "2026-12-09"
    now = bid_record(durham, MatrixService(Scripted()))
    assert now["today"] == date.today().isoformat()


def test_a_typed_due_date_comes_from_the_details(tmp_path):
    ledger = Ledger(make_bid(tmp_path, [keyed("f_1", "proposal.due", "2027-03-03", "Due March 3 2027")]))
    m = ledger.bid.manifest()
    m.due, m.customer, m.team = "2027-04-01", "Alpha County", [{"name": "Sam", "role": "Bid manager"}, {"name": "Lee"}]
    ledger.bid.save(m)
    got = record(ledger)
    assert got["due"] == {"value": "2027-04-01", "source": "details", "fact_ids": [], "status": "typed"}
    assert got["customer"] == "Alpha County"
    assert got["team"] == [{"name": "Sam", "role": "Bid manager"}, {"name": "Lee", "role": ""}]


def test_with_no_typed_date_the_documents_give_it_with_the_fact(tmp_path):
    ledger = Ledger(make_bid(tmp_path, [keyed("f_1", "proposal.due", "2027-03-03", "Due March 3 2027")],
                             documents=[{"no": 1, "doc_id": "doc", "file_name": "rfp.pdf", "playbook": "rfp"}]))
    due = bid_due(ledger)
    assert due is not None and (due["value"], due["source"], due["fact_ids"]) == ("2027-03-03", "documents", ["f_1"])
    assert due["status"] == text(ledger.state().value("proposal.due") or {}, "status")


def raced(tmp_path, *, typed_at, uploaded_at, typed="2027-04-01"):
    """A bid whose due date was typed at `typed_at` and whose addendum (it states 3 March) was uploaded at `uploaded_at`."""
    ledger = Ledger(make_bid(tmp_path, [keyed("f_1", "proposal.due", "2027-03-03", "Due March 3 2027")],
                             documents=[{"no": 1, "doc_id": "doc", "file_name": "add.pdf", "playbook": "change-addendum"}]))
    m = ledger.bid.manifest()
    m.due, m.due_set_at, m.documents[0].added_at, m.documents[0].label = typed, typed_at, uploaded_at, "Addendum 1"
    ledger.bid.save(m)
    return ledger


def test_a_document_uploaded_after_the_typed_date_wins_and_says_what_it_replaced(tmp_path):
    due = bid_due(raced(tmp_path, typed_at="2026-12-01T10:00:00Z", uploaded_at="2026-12-02T09:00:00Z"))
    assert due is not None and (due["value"], due["source"], due["fact_ids"]) == ("2027-03-03", "documents", ["f_1"])
    assert due["overridden"] == {"value": "2027-04-01", "source": "details", "at": "2026-12-01T10:00:00Z"}
    assert due["why"] == "Addendum 1 was uploaded on 2026-12-02, after the date was typed on 2026-12-01"


def test_a_date_typed_after_the_upload_wins_and_names_the_document_it_replaced(tmp_path):
    due = bid_due(raced(tmp_path, typed_at="2026-12-03T10:00:00Z", uploaded_at="2026-12-02T09:00:00Z"))
    assert due is not None and (due["value"], due["source"], due["status"]) == ("2027-04-01", "details", "typed")
    assert due["overridden"] == {"value": "2027-03-03", "source": "documents", "at": "2026-12-02T09:00:00Z"}
    assert "typed on 2026-12-03, after Addendum 1 was uploaded on 2026-12-02" in due["why"]


def test_a_typed_date_with_no_time_kept_always_wins_and_overrides_nothing(tmp_path):
    due = bid_due(raced(tmp_path, typed_at="", uploaded_at="2026-12-02T09:00:00Z"))
    assert due == {"value": "2027-04-01", "source": "details", "fact_ids": [], "status": "typed"}


def test_switch_due_stamps_the_typed_date_now_or_as_of_the_upload(tmp_path):
    ledger = raced(tmp_path, typed_at="2026-12-01T10:00:00Z", uploaded_at="2026-12-02T09:00:00Z")  # the document wins
    switch_due(ledger)  # keep the typed date: stamped now, so it is the newest
    stamped = ledger.bid.manifest().due_set_at
    assert stamped > "2026-12-02T09:00:00Z"
    due = bid_due(ledger)
    assert due is not None and (due["value"], due["source"]) == ("2027-04-01", "details")
    switch_due(ledger)  # use the document's: the typed date as of the upload, a tie goes to the document
    assert ledger.bid.manifest().due_set_at == "2026-12-02T09:00:00Z"
    due = bid_due(ledger)
    assert due is not None and due["source"] == "documents"


def test_switch_due_is_refused_when_the_two_no_longer_compete(tmp_path):
    ledger = Ledger(make_bid(tmp_path, [keyed("f_1", "proposal.due", "2027-03-03", "Due March 3 2027")]))
    with pytest.raises(BadRequest, match="not decided between"):
        switch_due(ledger)


def test_a_value_the_team_set_is_the_teams(tmp_path):
    ledger = Ledger(make_bid(tmp_path, [keyed("f_1", "proposal.due", "2027-03-03", "Due March 3 2027")]))
    ledger.set_value("proposal.due", "2027-03-10", "correction", reason="extended")
    due = bid_due(ledger)
    assert due is not None and (due["value"], due["source"], due["fact_ids"], due["status"]) == ("2027-03-10", "team", [], "decided")


def test_a_value_from_internal_notes_is_named_so_with_no_fact(tmp_path):
    notes = {"no": 1, "doc_id": "doc", "file_name": "deal.txt", "playbook": "deal-notes"}
    ledger = Ledger(make_bid(tmp_path, [keyed("f_1", "proposal.due", "2027-03-03", "Due March 3", level=2)], documents=[notes]))
    due = bid_due(ledger)
    assert due is not None and (due["source"], due["fact_ids"], due["value"]) == ("internal notes", [], "2027-03-03")


def test_no_due_anywhere_is_none(tmp_path):
    assert bid_due(Ledger(make_bid(tmp_path, [fact("f_1", "B", "Buyer", [cite("p1.1", 1, "Buyer.")])]))) is None


def test_a_bid_with_no_facts_is_documents_and_one_being_read_is_reading(tmp_path):
    ledger = Ledger(make_bid(tmp_path, []))
    assert record(ledger)["status"] == "documents" and record(ledger, reading=True)["status"] == "reading"


def test_progress_counts_conflicts_values_outline_and_cards(tmp_path):
    ledger = Ledger(make_bid(tmp_path, [keyed("f_1", "proposal.due", "2027-03-03", "Due March 3 2027")]))
    store_outline(ledger.bid.paths, {"created": "2026-12-08T10:00:00+00:00", "parts": [{"key": "S1"}, {"key": "S2"}]})
    got = record(ledger)["progress"]
    assert got["latest_outline"] is not None and (got["latest_outline"]["created"], got["latest_outline"]["parts"]) == (
        "2026-12-08T10:00:00+00:00", 2)
    assert got["latest_outline"]["id"].startswith("o_")
    assert got["cards"]["stale"] == [] and "Key dates" in got["cards"]["not_made"]
    assert got["matrix_drafted"] is False
