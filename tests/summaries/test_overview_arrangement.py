"""The sidecar of a planned Overview: the role, the standard Overview and the way back, the reader's arrangement, and the
suggestions derived from the bid as it is. A bid with no sidecar is untouched."""

import pytest
from overviewkit import EMPTY, cols, ledger_of, sections
from ledger_kit import MORE, make_bid

from fact_extractor.ledger import BadRequest, Ledger
from fact_extractor.llm import Scripted
from fact_extractor.store import read_json_or
from fact_extractor.summaries import arrange_ops as ops
from fact_extractor.summaries import arrangement as A
from fact_extractor.summaries import layout as L
from fact_extractor.summaries import planner
from fact_extractor.summaries import widgets as W

QUIET = Scripted(completions=lambda system, user: "{}")


async def planned(tmp_path, **over):
    ledger = ledger_of(tmp_path)
    got = await planner.plan_overview(QUIET, ledger, sections(**over))
    return ledger, got.plan


def test_a_bid_with_no_sidecar_is_left_alone(tmp_path):
    ledger = Ledger(make_bid(tmp_path, MORE))
    bid = ledger.bid
    assert A.read(bid) is None and A.locked(bid) == ()
    assert A.set_role(bid, "bid_writer") is None and A.show_standard(bid) is None and A.back_to_planned(bid) is None
    assert A.mark_arranged(bid) is None and A.decline(bid, "add:forms") is None and A.suggestions(ledger, sections()) == []
    assert not bid.paths.overview_plan.exists() and not bid.paths.overview.exists()


async def test_the_role_changes_the_order_until_the_reader_arranges_the_overview(tmp_path):
    ledger, plan = await planned(tmp_path)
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


async def test_the_standard_overview_and_the_way_back(tmp_path):
    ledger, plan = await planned(tmp_path, scoring={"rows": EMPTY})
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


async def test_the_way_back_clears_the_readers_arrangement_and_frees_the_role(tmp_path):
    ledger, plan = await planned(tmp_path, scoring={"rows": EMPTY})
    bid = ledger.bid
    planned_cols = cols(bid)
    ops.move(bid, "dates", "last")  # the reader arranges: the role is locked
    with pytest.raises(BadRequest, match="by hand"):
        A.set_role(bid, "bid_writer")
    back = A.back_to_planned(bid)  # one step from an arranged Overview that is not the standard one
    assert back["arranged_by_reader"] is False and back["standard"] is False and cols(bid) == planned_cols
    assert A.set_role(bid, "bid_writer")["role"] == "bid_writer"


async def test_a_card_left_off_that_now_holds_something_is_suggested(tmp_path):
    ledger, plan = await planned(tmp_path, scoring={"rows": EMPTY})
    found = [s for s in A.suggestions(ledger, sections()) if s["kind"] == "show"]
    assert found == [{"id": "show:scoring", "kind": "show", "key": "scoring", "title": "Scoring criteria",
                      "text": "Scoring criteria was left off, but 1 of its rows now cite a fact"}]
    assert not [s for s in A.suggestions(ledger, sections(scoring={"rows": EMPTY})) if s["kind"] == "show"]  # still empty
    ops.show(ledger.bid, "scoring")  # the reader shows it: nothing to suggest
    assert not [s for s in A.suggestions(ledger, sections()) if s["kind"] == "show"]


async def test_a_document_type_without_its_card_is_suggested_and_can_be_declined(tmp_path):
    ledger, plan = await planned(tmp_path)
    assert not A.suggestions(ledger, sections())  # every kind with facts has its card
    [changed] = [d for d in W.on_bid(ledger.bid) if d["planned"] == "changed"]
    ops.undo(ledger.bid, {"what": "add", "card": changed["id"], "title": "x", "before": {}, "after": {}})  # taken off
    [s] = A.suggestions(ledger, sections())
    assert s == {"id": "add:changed", "kind": "add", "key": "changed", "title": "What changed",
                 "text": "What changed: an addendum or a reissued RFP was read (1 facts)"}
    assert A.decline(ledger.bid, "add:changed")["declined"] == ["add:changed"]
    assert A.suggestions(ledger, sections()) == []
    A.decline(ledger.bid, "add:changed")
    assert read_json_or(ledger.bid.paths.overview_plan, None)["declined"] == ["add:changed"]  # once
