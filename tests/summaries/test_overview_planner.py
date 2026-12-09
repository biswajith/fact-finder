"""The planned Overview, in code with no model: the eight system cards laid out at once in the role's order, `settle` (the left-off
rule after the first batch), and the suggestions (a card for a kind of document read, library cards)."""

import pytest
from overviewkit import cols, ledger_of, library_widget, write, write_all

from fact_extractor.store import read_json_or
from fact_extractor.summaries import arrange_ops as ops
from fact_extractor.summaries import arrangement, card_results, planner, profiles, suggestions
from fact_extractor.summaries import layout as L
from fact_extractor.summaries import widgets as W
from fact_extractor.summaries.card_defs import SYSTEM_IDS


def why_of(plan, key):
    return next(x for x in plan["why"] if x["key"] == key)


# --- the immediate layout -----------------------------------------------------------------------------------


def test_all_eight_cards_are_laid_out_at_once_before_any_card_is_written(tmp_path):
    bid = ledger_of(tmp_path).bid
    plan = planner.plan_overview(bid)
    assert card_results.read_all(bid) == {}  # nothing written yet
    assert sorted(k for c in cols(bid) for k in c) == sorted(L.CARDS) and L.read(bid.paths, W.card_ids(bid))["hidden"] == []
    assert plan["left_off"] == [] and plan["settled"] is False and plan["agent_layout"]["hidden"] == []
    assert [why_of(plan, k)["kind"] for k in L.CARDS] == ["kept"] * 8


def test_the_bid_manager_and_the_bid_writer_read_in_their_own_order(tmp_path):
    manager = planner.plan_overview(ledger_of(tmp_path, name="m").bid)
    writer = planner.plan_overview(ledger_of(tmp_path, name="w").bid, role="bid_writer")
    assert manager["role"] == "bid_manager" and writer["role"] == "bid_writer"
    flat = lambda plan: arrangement.reading_order(plan["agent_layout"]["columns"])  # noqa: E731
    assert flat(manager)[:3] == ["gates", "submission", "dates"] and flat(writer)[:2] == ["requirements", "buyer"]
    one = flat(manager)
    assert manager["agent_layout"]["columns"] == [one[0::2], one[1::2]]  # dealt one by one
    assert sorted(flat(writer)) == sorted(L.CARDS)


def test_the_layout_and_the_sidecar_are_written_and_a_second_plan_changes_nothing(tmp_path):
    bid = ledger_of(tmp_path).bid
    plan = planner.plan_overview(bid)
    side = read_json_or(bid.paths.overview_plan, None)
    assert side == plan and side["planned_at"] and side["planned_by"] == "assistant" and side["declined"] == []
    assert side["agent_layout"] == {"columns": cols(bid), "hidden": []}
    assert planner.plan_overview(bid, role="bid_writer") == plan  # already laid out: as it is


def test_an_unknown_role_is_refused(tmp_path):
    with pytest.raises(Exception, match="role"):
        planner.plan_overview(ledger_of(tmp_path).bid, role="ceo")


def test_every_system_card_has_a_title_and_a_place_in_the_profiles():
    assert set(planner.TITLES) == set(L.CARDS) == set(SYSTEM_IDS) and set(profiles.ORDERS["bid_manager"]) >= set(L.CARDS)


# --- settle -------------------------------------------------------------------------------------------------


def test_settle_hides_a_card_whose_answer_cites_no_fact(tmp_path):
    bid = ledger_of(tmp_path).bid
    planner.plan_overview(bid)
    write_all(bid, empty=("scoring", "contract"))
    got = planner.settle(bid)
    assert got["settled"] is True and sorted(got["left_off"]) == ["contract", "scoring"]
    assert set(L.read(bid.paths, W.card_ids(bid))["hidden"]) == {"scoring", "contract"}
    assert sorted(k for c in cols(bid) for k in c) == sorted(set(L.CARDS) - {"scoring", "contract"})
    assert why_of(got, "scoring") == {"key": "scoring", "title": "Scoring criteria", "kind": "left_off",
                                      "text": "Scoring criteria left off: its answer cites no fact"}
    assert why_of(got, "buyer")["text"] == "Buyer information kept: its answer cites 1 facts"
    assert got["agent_layout"] == {"columns": cols(bid), "hidden": got["agent_layout"]["hidden"]} and set(got["agent_layout"]["hidden"]) == {"scoring", "contract"}


def test_settle_leaves_gates_submission_key_dates_and_failed_cards_shown(tmp_path):
    bid = ledger_of(tmp_path).bid
    planner.plan_overview(bid)
    write_all(bid, empty=("gates", "submission", "dates", "buyer"), failed=("buyer",))  # buyer failed: nothing says it is empty
    got = planner.settle(bid)
    assert got["left_off"] == [] and L.read(bid.paths, W.card_ids(bid))["hidden"] == []
    assert why_of(got, "gates")["text"] == "Go/no-go gates kept: it is always shown"


def test_settle_waits_for_every_system_card_and_acts_once(tmp_path):
    bid = ledger_of(tmp_path).bid
    planner.plan_overview(bid)
    write(bid, "scoring")  # one card written, the rest not: the first batch is not over
    assert planner.settle(bid) is None and read_json_or(bid.paths.overview_plan, None)["settled"] is False
    write_all(bid, empty=("scoring",))
    assert planner.settle(bid) is not None
    write(bid, "questions")  # a later batch: nothing is hidden again
    assert planner.settle(bid) is None and L.read(bid.paths, W.card_ids(bid))["hidden"] == ["scoring"]


def test_settle_hides_nothing_once_the_reader_arranged(tmp_path):
    bid = ledger_of(tmp_path).bid
    planner.plan_overview(bid)
    ops.move(bid, "dates", "last")
    arranged = cols(bid)
    write_all(bid, empty=("scoring",))
    assert planner.settle(bid) is None and cols(bid) == arranged and L.read(bid.paths, W.card_ids(bid))["hidden"] == []
    assert read_json_or(bid.paths.overview_plan, None)["settled"] is False


def test_settle_does_nothing_for_a_bid_the_assistant_did_not_lay_out(tmp_path):
    bid = ledger_of(tmp_path).bid
    write_all(bid, empty=("scoring",))
    assert planner.settle(bid) is None and not bid.paths.overview.exists()


def test_the_way_back_keeps_the_settled_hides_and_frees_the_role(tmp_path):
    bid = ledger_of(tmp_path).bid
    planner.plan_overview(bid)
    write_all(bid, empty=("scoring",))
    planner.settle(bid)
    settled = cols(bid)
    ops.move(bid, "dates", "last")  # the reader arranges: the role is locked
    with pytest.raises(Exception, match="by hand"):
        arrangement.set_role(bid, "bid_writer")
    back = arrangement.back_to_planned(bid)
    assert back["arranged_by_reader"] is False and cols(bid) == settled and L.read(bid.paths, W.card_ids(bid))["hidden"] == ["scoring"]
    assert arrangement.set_role(bid, "bid_writer")["role"] == "bid_writer" and L.read(bid.paths, W.card_ids(bid))["hidden"] == ["scoring"]


# --- suggestions --------------------------------------------------------------------------------------------


def planned(tmp_path, **kw):
    ledger = ledger_of(tmp_path, **kw)
    planner.plan_overview(ledger.bid)
    return ledger


def test_a_card_is_offered_for_each_kind_of_document_that_gave_facts(tmp_path):
    ledger = planned(tmp_path)
    found = {s["key"]: s for s in suggestions.suggestions(ledger)}
    assert set(found) == {"buyer_told", "competitors", "changed"}  # the form gave no fact: nothing offered
    assert found["buyer_told"] == {"id": "add:buyer_told", "kind": "add", "key": "buyer_told", "title": "What the buyer told us",
                                   "text": "What the buyer told us: a call transcript or our deal notes was read (2 facts)"}
    assert found["changed"]["text"] == "What changed: an addendum or a reissued RFP was read (1 facts)"
    assert card_results.card_of(ledger.bid, "buyer_told") is None  # offered, not added


def test_a_kind_with_no_document_in_the_bid_is_not_offered(tmp_path):
    assert suggestions.suggestions(planned(tmp_path, facts=[], documents=[])) == []


def test_nothing_is_offered_for_a_bid_the_assistant_did_not_lay_out(tmp_path):
    assert suggestions.suggestions(ledger_of(tmp_path)) == []


def test_a_card_that_the_bid_already_has_is_not_offered_again(tmp_path):
    ledger = planned(tmp_path)
    ops.add_card(ledger.bid, "What changed", "Write what changed.", card_id="changed")
    assert "changed" not in {s["key"] for s in suggestions.suggestions(ledger)}


def test_a_library_widget_that_picks_three_facts_is_offered_with_its_description_as_the_prompt(tmp_path):
    ledger = planned(tmp_path)
    good = library_widget(ledger.bid.layout, "Deadlines")
    library_widget(ledger.bid.layout, "Requirements", {"codes": ["R"]})  # one fact only
    [s] = [s for s in suggestions.suggestions(ledger) if s["key"] == good]
    assert s == {"id": f"add:{good}", "kind": "add", "key": good, "title": "Deadlines", "text": "Deadlines: from the library, 4 facts of this bid fit it"}
    assert suggestions.card_spec(ledger.bid, good) == ("Deadlines", "Show Deadlines")
    assert len([x for x in suggestions.suggestions(ledger) if x["key"] not in {"buyer_told", "competitors", "changed"}]) == 1


def test_at_most_three_library_widgets_are_offered_and_a_declined_one_is_not(tmp_path):
    ledger = planned(tmp_path)
    ids = [library_widget(ledger.bid.layout, f"Library {n}") for n in range(5)]
    own = lambda: [s["key"] for s in suggestions.suggestions(ledger) if s["key"] in ids]  # noqa: E731
    assert len(own()) == 3
    arrangement.decline(ledger.bid, f"add:{own()[0]}")
    assert len(own()) == 3  # the next one takes its place


def test_a_card_left_off_whose_answer_now_cites_a_fact_is_offered_to_show(tmp_path):
    ledger = planned(tmp_path)
    bid = ledger.bid
    write_all(bid, empty=("scoring",))
    planner.settle(bid)
    assert not [s for s in suggestions.suggestions(ledger) if s["kind"] == "show"]  # still empty
    write(bid, "scoring", "f_1", "f_2")
    [s] = [s for s in suggestions.suggestions(ledger) if s["kind"] == "show"]
    assert s == {"id": "show:scoring", "kind": "show", "key": "scoring", "title": "Scoring criteria",
                 "text": "Scoring criteria was left off, but its answer now cites 2 facts"}
    ops.show(bid, "scoring")  # the reader shows it: nothing to offer
    assert not [s for s in suggestions.suggestions(ledger) if s["kind"] == "show"]


def test_accepting_adds_the_card_with_its_shipped_prompt_and_does_not_lock_the_role(tmp_path):
    ledger = planned(tmp_path)
    bid = ledger.bid
    title, prompt = suggestions.card_spec(bid, "buyer_told")
    record = ops.add_card(bid, title, prompt, card_id="buyer_told", by_reader=False)
    added = card_results.card_of(bid, "buyer_told")
    assert added is not None and added.kind == "suggested" and added.prompt == prompt and added.title == "What the buyer told us"
    assert record["what"] == "add" and record["card"] == "buyer_told" and record["after"]["col"] is not None
    assert read_json_or(bid.paths.overview_plan, None)["arranged_by_reader"] is False
    assert arrangement.set_role(bid, "bid_writer")["role"] == "bid_writer"  # the role stays free
    assert "buyer_told" in {k for c in cols(bid) for k in c}
    ops.undo(bid, record)  # one click back
    assert card_results.card_of(bid, "buyer_told") is None
