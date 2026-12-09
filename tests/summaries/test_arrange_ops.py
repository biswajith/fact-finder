"""The layout operations of the chat and the page, each with its record and its undo; the always-shown cards of a planned
Overview; the freedom of a bid the assistant did not lay out."""

import pytest
from overviewkit import cols, ledger_of, library_widget, sections
from ledger_kit import MORE, make_bid

from fact_extractor.ledger import BadRequest, Conflict
from fact_extractor.llm import Scripted
from fact_extractor.store import read_json_or
from fact_extractor.summaries import arrange_ops as ops
from fact_extractor.summaries import layout as L
from fact_extractor.summaries import planner
from fact_extractor.summaries import widgets as W

FIELDS = {"title": "Insurance", "about": "Insurance levels", "scope": {"words": ["insur"]}}


@pytest.fixture
def legacy(tmp_path):
    return make_bid(tmp_path, MORE)


@pytest.fixture
async def bid(tmp_path):
    ledger = ledger_of(tmp_path)
    await planner.plan_overview(Scripted(completions=lambda s, u: "{}"), ledger, sections())
    return ledger.bid


def where(bid, card):
    return ops._where(cols(bid), card)


def test_hide_and_show_and_their_undo(legacy):
    before = where(legacy, "scoring")
    rec = ops.hide(legacy, "scoring")
    assert rec == {"what": "hide", "card": "scoring", "title": "Scoring criteria", "widget_id": "", "before": before,
                   "after": {"col": None, "at": None}}
    assert "scoring" in L.read(legacy.paths)["hidden"]
    back = ops.undo(legacy, rec)
    assert back["what"] == "show" and where(legacy, "scoring") == before  # put back where it was
    shown = ops.undo(legacy, ops.hide(legacy, "buyer"))
    assert shown["after"] == where(legacy, "buyer")
    rec = ops.show(legacy, "buyer")  # shown already: nothing changes
    assert rec["before"] == rec["after"]
    hid = ops.hide(legacy, "questions")
    shown = ops.show(legacy, "questions")
    assert shown["before"] == {"col": None, "at": None} and ops.undo(legacy, shown)["what"] == "hide"
    assert "questions" in L.read(legacy.paths)["hidden"] and hid["what"] == "hide"


def test_a_bid_the_assistant_did_not_lay_out_may_hide_anything_and_gets_no_sidecar(legacy):
    for card in ("gates", "submission", "dates"):
        ops.hide(legacy, card)
    assert not legacy.paths.overview_plan.exists()
    with pytest.raises(BadRequest, match="unknown card"):
        ops.hide(legacy, "nope")


def test_move_first_last_before_after_and_undo(legacy):
    assert cols(legacy) == [["dates", "gates", "buyer", "scoring"], ["submission", "requirements", "contract", "questions"]]
    rec = ops.move(legacy, "scoring", "first")
    assert rec["before"] == {"col": 0, "at": 3} and rec["after"] == {"col": 0, "at": 0} and cols(legacy)[0][0] == "scoring"
    rec2 = ops.move(legacy, "dates", "after", relative_to="contract")
    assert cols(legacy)[1] == ["submission", "requirements", "contract", "dates", "questions"] and rec2["after"] == {"col": 1, "at": 3}
    ops.move(legacy, "gates", "before", relative_to="submission")
    assert cols(legacy)[1][0] == "gates"
    assert cols(legacy) == [["scoring", "buyer"], ["gates", "submission", "requirements", "contract", "dates", "questions"]]
    assert ops.move(legacy, "scoring", "last")["after"] == {"col": 0, "at": 1}  # the foot of the shorter column
    assert ops._target([["a"], ["b"]], "last", "") == (1, 1)  # equal columns: the right one
    for bad in (("middle", ""), ("before", ""), ("before", "scoring"), ("after", "nope")):
        with pytest.raises(BadRequest):
            ops.move(legacy, "scoring", bad[0], relative_to=bad[1])


def test_a_move_is_undone_only_where_it_put_the_card(legacy):
    rec = ops.move(legacy, "scoring", "first")
    ops.move(legacy, "buyer", "first")  # moves scoring down by one place
    with pytest.raises(Conflict, match="no longer where that move put it"):
        ops.undo(legacy, rec)
    rec = ops.move(legacy, "contract", "first")
    undone = ops.undo(legacy, rec)
    assert where(legacy, "contract") == rec["before"] and undone["before"] == rec["after"]
    hidden = ops.move(legacy, "dates", "last")
    ops.hide(legacy, "dates")
    with pytest.raises(Conflict):
        ops.undo(legacy, hidden)
    with pytest.raises(BadRequest, match="hidden"):
        ops.move(legacy, "dates", "first")


def test_a_widget_is_added_at_the_foot_of_the_shorter_column_and_undone(legacy):
    rec = ops.add_widget(legacy, W.definition(FIELDS, shape="writeup", made="test"))
    assert rec["what"] == "add" and rec["widget_id"] == rec["card"] and rec["title"] == "Insurance"
    assert rec["before"] == {"col": None, "at": None} and rec["after"] == {"col": 0, "at": 4}
    assert W.card_ids(legacy) == [rec["card"]]
    gone = ops.undo(legacy, rec)
    assert W.card_ids(legacy) == [] and gone["what"] == "remove" and cols(legacy) == [list(L.LEFT), list(L.RIGHT)]
    with pytest.raises(Conflict, match="no longer on this Overview"):
        ops.undo(legacy, rec)


def test_a_library_widget_is_shown_and_undone_but_stays_in_the_library(legacy):
    wid = library_widget(legacy.layout)
    rec = ops.add_from_library(legacy, wid)
    assert rec["what"] == "add_library" and rec["card"] == wid and wid in W.card_ids(legacy)
    with pytest.raises(BadRequest, match="already"):
        ops.add_from_library(legacy, wid)
    ops.undo(legacy, rec)
    assert W.card_ids(legacy) == [] and [d["id"] for d in W.read_library(legacy.layout)] == [wid]
    with pytest.raises(Exception, match="no library widget"):
        ops.add_from_library(legacy, "wg_0000000000")


async def test_gates_submission_and_key_dates_cannot_be_hidden_on_a_planned_overview(bid):
    for card in ("gates", "submission", "dates"):
        with pytest.raises(BadRequest, match="always shown"):
            ops.hide(bid, card)
    assert "gates" not in L.read(bid.paths, W.card_ids(bid))["hidden"]
    ops.hide(bid, "scoring")  # any other card may be


async def test_every_operation_marks_a_planned_overview_as_arranged(bid):
    marked = lambda: read_json_or(bid.paths.overview_plan, None)["arranged_by_reader"]  # noqa: E731
    assert marked() is False
    ops.show(bid, "gates")  # nothing to change, still the reader's act
    assert marked() is True


async def test_an_accepted_suggestion_does_not_mark_the_overview_arranged(bid):
    marked = lambda: read_json_or(bid.paths.overview_plan, None)["arranged_by_reader"]  # noqa: E731
    ops.show(bid, "scoring", by_reader=False)
    assert marked() is False
    ops.add_widget(bid, W.definition(FIELDS, shape="writeup", made="test"), by_reader=False)
    assert marked() is False
