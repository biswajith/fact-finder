"""The sidecar of a planned Overview: the role, the standard Overview and the way back, the reader's arrangement, and the
suggestions derived from the bid as it is. A bid with no sidecar is untouched."""

import pytest
from overviewkit import cols, ledger_of, write_all
from ledger_kit import MORE, make_bid

from fact_extractor.ledger import BadRequest, Ledger
from fact_extractor.store import read_json_or
from fact_extractor.summaries import arrange_ops as ops
from fact_extractor.summaries import arrangement as A
from fact_extractor.summaries import layout as L
from fact_extractor.summaries import planner, suggestions
from fact_extractor.summaries import widgets as W

def planned(tmp_path, empty=()):
    """A bid laid out, its first batch of cards written and settled: the `empty` cards cite no fact."""
    ledger = ledger_of(tmp_path)
    plan = planner.plan_overview(ledger.bid)
    if empty:
        write_all(ledger.bid, empty=empty)
        plan = planner.settle(ledger.bid)
    return ledger, plan


def test_a_bid_with_no_sidecar_is_left_alone(tmp_path):
    ledger = Ledger(make_bid(tmp_path, MORE))
    bid = ledger.bid
    assert A.read(bid) is None and A.locked(bid) == ()
    assert A.set_role(bid, "bid_writer") is None and A.show_standard(bid) is None and A.back_to_planned(bid) is None
    assert A.mark_arranged(bid) is None and A.decline(bid, "add:forms") is None and suggestions.suggestions(ledger) == []
    assert not bid.paths.overview_plan.exists() and not bid.paths.overview.exists()


def test_the_role_changes_the_order_until_the_reader_arranges_the_overview(tmp_path):
    ledger, plan = planned(tmp_path)
    bid = ledger.bid
    got = A.set_role(bid, "bid_writer")
    assert got["role"] == "bid_writer" and A.reading_order(cols(bid))[:2] == ["requirements", "buyer"]
    assert got["agent_layout"]["columns"] == cols(bid)
    with pytest.raises(BadRequest, match="role"):
        A.set_role(bid, "ceo")
    ops.move(bid, "dates", "first")  # the reader moves a card
    assert read_json_or(bid.paths.overview_plan, None)["arranged_by_reader"] is True
    with pytest.raises(BadRequest, match="by hand"):
        A.set_role(bid, "bid_manager")


def test_the_standard_overview_and_the_way_back(tmp_path):
    ledger, plan = planned(tmp_path, empty=("scoring",))
    bid = ledger.bid
    planned_cols = cols(bid)
    got = A.show_standard(bid)
    now = L.read(bid.paths, W.card_ids(bid))
    assert got["standard"] is True and now["columns"] == [list(L.LEFT), list(L.RIGHT)]
    assert set(now["hidden"]) == set(W.card_ids(bid)) and got["agent_layout"] == plan["agent_layout"]  # kept for the way back
    assert A.locked(bid) == ()  # the lock does not apply to the standard Overview
    back = A.back_to_planned(bid)
    assert back["standard"] is False and cols(bid) == planned_cols and L.read(bid.paths, W.card_ids(bid))["hidden"] == ["scoring"]
    assert A.locked(bid) == A.ALWAYS


def test_the_way_back_clears_the_readers_arrangement_and_frees_the_role(tmp_path):
    ledger, plan = planned(tmp_path, empty=("scoring",))
    bid = ledger.bid
    planned_cols = cols(bid)
    ops.move(bid, "dates", "last")  # the reader arranges: the role is locked
    with pytest.raises(BadRequest, match="by hand"):
        A.set_role(bid, "bid_writer")
    back = A.back_to_planned(bid)  # one step from an arranged Overview that is not the standard one
    assert back["arranged_by_reader"] is False and back["standard"] is False and cols(bid) == planned_cols
    assert A.set_role(bid, "bid_writer")["role"] == "bid_writer"


def test_a_suggestion_can_be_declined_and_is_not_made_again(tmp_path):
    ledger, plan = planned(tmp_path)
    assert "add:changed" in [s["id"] for s in suggestions.suggestions(ledger)]
    assert A.decline(ledger.bid, "add:changed")["declined"] == ["add:changed"]
    assert "add:changed" not in [s["id"] for s in suggestions.suggestions(ledger)]
    A.decline(ledger.bid, "add:changed")
    assert read_json_or(ledger.bid.paths.overview_plan, None)["declined"] == ["add:changed"]  # once
