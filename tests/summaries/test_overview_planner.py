"""The planned Overview: built-in cards kept or left off by status, cards for the kinds of document read, at most three
library widgets picked by a scripted model and checked again by code, the role's order, and what is written."""

import json

import pytest
from overviewkit import EMPTY, TITLES, cols, ledger_of, library_widget, sections

from fact_extractor.llm import Scripted
from fact_extractor.store import read_json_or
from fact_extractor.summaries import arrangement, planner, profiles
from fact_extractor.summaries import layout as L
from fact_extractor.summaries import widgets as W


def pick(*ids):
    return Scripted(completions=lambda system, user: json.dumps({"pick": list(ids)}))


def quiet():
    return Scripted(completions=lambda system, user: pytest.fail("no model call was expected"))


def why_of(plan, key):
    return next(x for x in plan["why"] if x["key"] == key)


async def test_a_built_in_card_is_left_off_only_when_written_and_nothing_cites_a_fact(tmp_path):
    ledger = ledger_of(tmp_path)
    got = await planner.plan_overview(quiet(), ledger, sections(scoring={"rows": EMPTY}, contract={"written": False}))
    assert got.plan["left_off"] == ["scoring"]
    assert why_of(got.plan, "scoring") == {"key": "scoring", "title": "Scoring criteria", "kind": "left_off",
                                           "text": "Scoring criteria left off: nothing on it cites a fact in what was read"}
    assert "scoring" in L.read(ledger.bid.paths, W.card_ids(ledger.bid))["hidden"]
    assert why_of(got.plan, "contract")["kind"] == "kept"  # not written: kept


async def test_gates_submission_and_key_dates_are_always_kept(tmp_path):
    empty = {"rows": EMPTY, "facts": 0}
    got = await planner.plan_overview(quiet(), ledger_of(tmp_path), sections(gates=empty, submission=empty, dates=empty))
    assert got.plan["left_off"] == []
    assert [why_of(got.plan, k)["text"] for k in ("gates", "submission", "dates")] == [
        "Go/no-go gates kept: it is always shown", "Submission instructions kept: it is always shown", "Key dates kept: it is always shown"]


async def test_a_card_is_added_for_each_kind_of_document_that_gave_facts(tmp_path):
    ledger = ledger_of(tmp_path)
    got = await planner.plan_overview(quiet(), ledger, sections())
    mine = {W.find(ledger.bid, i)["planned"]: W.find(ledger.bid, i) for i in W.card_ids(ledger.bid)}
    assert set(mine) == {"buyer_told", "competitors", "changed"}  # the form gave no fact: left off
    assert mine["buyer_told"]["scope"]["playbooks"] == ["call-transcript", "deal-notes"]
    assert mine["changed"]["shape"] == "changes"
    assert why_of(got.plan, mine["buyer_told"]["id"]) == {
        "key": mine["buyer_told"]["id"], "title": "What the buyer told us", "kind": "added",
        "text": "What the buyer told us added: a call transcript or our deal notes was read (2 facts)"}
    assert why_of(got.plan, "forms") == {"key": "forms", "title": "Forms to complete", "kind": "left_off",
                                         "text": "Forms to complete left off: a form to fill in was read, but no fact in it fits this card"}
    assert sorted(got.to_write) == sorted(mine[k]["id"] for k in ("buyer_told", "competitors"))  # the changes card is not written


async def test_a_kind_with_no_document_in_the_bid_is_not_mentioned(tmp_path):
    ledger = ledger_of(tmp_path, facts=[], documents=[])
    got = await planner.plan_overview(quiet(), ledger, sections())
    assert W.card_ids(ledger.bid) == [] and [x["kind"] for x in got.plan["why"]] == ["kept"] * 8


async def test_the_bid_manager_and_the_bid_writer_read_in_their_own_order(tmp_path):
    manager = await planner.plan_overview(quiet(), ledger_of(tmp_path, name="m"), sections())
    writer = await planner.plan_overview(quiet(), ledger_of(tmp_path, name="w"), sections(), role="bid_writer")
    assert manager.plan["role"] == "bid_manager" and writer.plan["role"] == "bid_writer"
    flat = lambda plan: arrangement.reading_order(plan["agent_layout"]["columns"])  # noqa: E731
    assert flat(manager.plan)[:3] == ["gates", "submission", "dates"]
    assert flat(writer.plan)[:2] == ["requirements", "buyer"]
    one = flat(manager.plan)
    assert manager.plan["agent_layout"]["columns"] == [one[0::2], one[1::2]]  # dealt one by one


async def test_the_layout_and_the_sidecar_are_written(tmp_path):
    ledger = ledger_of(tmp_path)
    got = await planner.plan_overview(quiet(), ledger, sections(scoring={"rows": EMPTY}))
    bid = ledger.bid
    side = read_json_or(bid.paths.overview_plan, None)
    assert side == got.plan
    assert {k: side[k] for k in ("planned_by", "role", "arranged_by_reader", "standard", "declined")} == {
        "planned_by": "assistant", "role": "bid_manager", "arranged_by_reader": False, "standard": False, "declined": []}
    assert side["planned_at"] and side["agent_layout"] == {"columns": cols(bid), "hidden": ["scoring"]}
    assert read_json_or(bid.paths.overview, None)["hidden"] == ["scoring"]
    again = await planner.plan_overview(quiet(), ledger, sections())  # a second run changes nothing
    assert again.plan == side and again.to_write == []


async def test_an_unknown_role_is_refused(tmp_path):
    with pytest.raises(Exception, match="role"):
        await planner.plan_overview(quiet(), ledger_of(tmp_path), sections(), role="ceo")


# --- the library -------------------------------------------------------------------------------------------


async def test_no_model_call_when_no_library_widget_passes_the_prefilter(tmp_path):
    ledger = ledger_of(tmp_path)
    library_widget(ledger.bid.layout, scope={"codes": ["R"]})  # one requirement fact only
    got = await planner.plan_overview(quiet(), ledger, sections())
    assert not [x for x in got.plan["why"] if x["kind"] == "library"]


async def test_the_pick_is_checked_by_code(tmp_path):
    ledger = ledger_of(tmp_path)
    good = library_widget(ledger.bid.layout, "Deadlines")
    thin = library_widget(ledger.bid.layout, "Requirements", {"codes": ["R"]})
    model = pick("wg_0000000000", thin, good, good)  # unknown, too few facts, fine, again
    got = await planner.plan_overview(model, ledger, sections())
    assert [x["key"] for x in got.plan["why"] if x["kind"] == "library"] == [good]
    assert why_of(got.plan, good)["text"] == "Deadlines added from the library: 4 facts on this bid"
    assert good in W.card_ids(ledger.bid) and thin not in W.card_ids(ledger.bid) and good in got.to_write
    assert len(model.asked) == 1 and good in model.asked[0][1] and thin not in model.asked[0][1]  # only candidates are offered


async def test_at_most_three_library_widgets_are_added(tmp_path):
    ledger = ledger_of(tmp_path)
    ids = [library_widget(ledger.bid.layout, f"Library {n}") for n in range(5)]
    got = await planner.plan_overview(pick(*ids), ledger, sections())
    assert [x["key"] for x in got.plan["why"] if x["kind"] == "library"] == ids[:3]


async def test_a_pick_is_rechecked_against_the_facts_it_would_use(tmp_path):
    ledger = ledger_of(tmp_path)
    good = library_widget(ledger.bid.layout)
    facts = ledger.state().facts
    found = planner._candidates(ledger.bid, facts)
    assert planner.checked_picks(json.dumps({"pick": [good]}), found, facts) == [good]
    assert planner.checked_picks(json.dumps({"pick": [good]}), found, facts[:3]) == []  # fewer than three facts now


async def test_a_failed_pick_adds_nothing_and_the_plan_is_still_written(tmp_path):
    library_widget(ledger_of(tmp_path, name="first").bid.layout)  # the library is shared by the bids of one folder

    def broken(system, user):
        raise RuntimeError("down")

    for n, answer in enumerate((broken, lambda s, u: "not json")):
        model = Scripted(completions=answer)
        got = await planner.plan_overview(model, ledger_of(tmp_path, name=f"b{n}"), sections())
        assert len(model.asked) == 1  # it was asked
        assert got.plan["planned_by"] == "assistant" and not [x for x in got.plan["why"] if x["kind"] == "library"]


def test_every_built_in_card_has_a_title_in_the_why_lines():
    assert set(TITLES) == set(L.CARDS) and set(profiles.ORDERS["bid_manager"]) >= set(L.CARDS)
