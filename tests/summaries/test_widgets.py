"""Overview widgets (docs/overview-widgets-proposal.md): the facts a scope selects, the stores, the layout, DEFINE and
REFINE, and writing a widget in the background. The model is scripted."""

import asyncio

import pytest
from ledger_kit import MORE, make_bid
from widgetkit import DEFINED, REFINED, widget_model

from fact_extractor.ledger import BadRequest, Ledger, NotFound
from fact_extractor.summaries import WidgetService
from fact_extractor.summaries import layout as L
from fact_extractor.summaries import widgets as W
from fact_extractor.summaries.define import categories_block, define, json_object, refine
from fact_extractor.summaries.writeup import PLAN_SYSTEM

FIELDS = {"title": "Deadlines", "about": "Every deadline, with its date", "scope": {"codes": ["D"], "words": ["due"]}}


def ids(facts):
    return [f["fact_id"] for f in facts]


@pytest.fixture
def bid(tmp_path):
    return make_bid(tmp_path, MORE)


# --- the scope ---------------------------------------------------------------------------------------------------


def test_a_scope_keeps_only_what_it_may_hold():
    s = W.scope_of({"codes": ["D", "NOPE", "D"], "flags": ["post-award", "replaced", "post-award"], "words": [" Due ", "due", 3, *[f"w{i}" for i in range(20)]],
                    "skip_levels": [4, 9, "2"], "without": ["X"], "fact_ids": ["f_1", "f_1"], "other": 1})
    assert s == {"codes": ["D"], "flags": ["post-award"], "words": ["due", *[f"w{i}" for i in range(11)]], "skip_levels": [4],
                 "without": ["x"], "fact_ids": ["f_1"]}  # "replaced" is not a flag to pick by: replaced facts never join
    assert W.scope_of(None) == {"codes": [], "flags": [], "words": [], "skip_levels": [], "without": [], "fact_ids": []}


def test_categories_words_and_exclusions_select_facts_in_document_order():
    facts = [*MORE, {**MORE[0], "fact_id": "f_x", "category": "R", "also": "D", "text": "Support due daily"}]
    assert ids(W.select(W.scope_of({"codes": ["D"]}), facts)) == ["f_d1", "f_d2", "f_d3", "f_x"]  # `also` counts
    assert ids(W.select(W.scope_of({"codes": ["D"], "words": ["march 3", "march 5"]}), facts)) == ["f_d1", "f_d2"]
    assert ids(W.select(W.scope_of({"codes": ["D"], "without": ["questions"]}), facts)) == ["f_d1", "f_d2", "f_x"]
    assert ids(W.select(W.scope_of({"words": ["email"]}), facts)) == ["f_s1"]  # no category: any


def test_a_flag_picks_the_facts_marked_with_it():
    facts = [{**MORE[0], "fact_id": "f_p", "text": "Report monthly", "flags": ["post-award"]},
             {**MORE[0], "fact_id": "f_r", "text": "Pay liquidated damages", "flags": ["risk", "post-award"]},
             {**MORE[0], "fact_id": "f_n", "text": "Submit by May", "flags": ["mandatory"]}]
    assert ids(W.select(W.scope_of({"flags": ["post-award"]}), facts)) == ["f_p", "f_r"]  # no word says "after award"
    assert ids(W.select(W.scope_of({"flags": ["risk", "mandatory"]}), facts)) == ["f_r", "f_n"]  # one of them
    assert ids(W.select(W.scope_of({"flags": ["post-award"], "words": ["pay"]}), facts)) == ["f_r"]  # and the rest


def test_a_word_matches_where_a_word_starts_never_inside_one():
    facts = [{**MORE[0], "fact_id": f"f_{i}", "text": t} for i, t in enumerate(
        ["Keep insurance coverage", "Disaster recovery planning", "Strategy covers planning", "$1,000,000 cover"])]
    assert ids(W.select(W.scope_of({"words": ["cover"]}), facts)) == ["f_0", "f_2", "f_3"]  # never "recovery"
    assert ids(W.select(W.scope_of({"words": ["insur"], "without": ["cover"]}), facts)) == []


def test_a_source_can_be_left_out_and_dead_facts_never_join():
    facts = [{**MORE[1], "level": 4}, {**MORE[2], "deleted": True}, {**MORE[3], "flags": ["replaced"]}, *MORE[4:]]
    assert ids(W.select(W.scope_of({"codes": ["D"]}), facts)) == ["f_d1", "f_d3"]
    assert ids(W.select(W.scope_of({"codes": ["D"], "skip_levels": [4]}), facts)) == ["f_d3"]


def test_an_example_never_feeds_a_widget_even_when_its_category_flag_word_or_id_fits():
    example = {**MORE[1], "fact_id": "f_ex", "text": "For example, deliver by March 4", "flags": ["mandatory", "example"]}
    facts = [*MORE, example]
    assert "f_ex" not in ids(W.select(W.scope_of({"codes": ["D"]}), facts))
    assert ids(W.select(W.scope_of({"flags": ["mandatory"], "words": ["deliver"]}), facts)) == []
    assert ids(W.select(W.scope_of({"fact_ids": ["f_ex", "f_d1"]}), facts)) == ["f_d1"]  # named by the chat: still left out
    assert "example" not in W.scope_of({"flags": ["example"]})["flags"]  # not a flag a widget picks by


def test_the_counts_given_to_define_leave_examples_out():
    from fact_extractor.summaries.define import flags_block
    example = {**MORE[0], "fact_id": "f_ex", "text": "For example, the buyer is Acme", "flags": ["mandatory", "example"]}
    assert categories_block([*MORE, example]) == categories_block(MORE)
    assert flags_block([*MORE, example]) == flags_block(MORE)


def test_a_pinned_scope_names_its_facts_and_is_not_portable():
    s = W.scope_of({"fact_ids": ["f_s1", "f_b1"], "codes": ["D"]})
    assert ids(W.select(s, MORE)) == ["f_b1", "f_s1"]  # the named facts, whatever the rest says
    assert not W.portable(s) and W.portable(W.scope_of({"codes": ["D"]}))


def test_a_preview_counts_the_facts_by_source_and_shows_a_few():
    facts = [{**f, "level": 2 if f["fact_id"] == "f_d2" else 1} for f in MORE]
    p = W.preview(W.scope_of({"codes": ["D"]}), facts)
    assert p["count"] == 3 and [s["fact_id"] for s in p["samples"]] == ["f_d1", "f_d2", "f_d3"]
    assert p["sources"] == [{"level": 1, "label": "the RFP and addenda", "count": 2}, {"level": 2, "label": "the call", "count": 1}]



def test_a_correction_says_which_facts_it_dropped_and_added():
    d = W.difference(W.scope_of({"codes": ["D"], "without": ["questions"]}), W.scope_of({"codes": ["D", "S"], "words": ["march 3", "submit"]}), MORE)
    assert [f["fact_id"] for f in d["dropped"]] == ["f_d2"] and d["dropped_count"] == 1
    assert d["added"] == [{"fact_id": "f_s1", "text": "Submit by email", "level": 1}] and d["added_count"] == 1
    assert W.difference(W.scope_of({"codes": ["D"]}), W.scope_of({"codes": ["D"]}), MORE) == {"dropped": [], "dropped_count": 0, "added": [], "added_count": 0}


# --- definitions and the stores -----------------------------------------------------------------------------------


def test_a_definition_is_checked():
    d = W.definition(FIELDS, shape="writeup", made="test")
    assert W.WIDGET_ID.match(d["id"]) and d["version"] == 1 and d["refresh"] == "on_open" and d["scope"]["codes"] == ["D"]
    for bad in ({**FIELDS, "title": " "}, {**FIELDS, "about": ""}, {**FIELDS, "refresh": "hourly"}, {**FIELDS, "title": "x" * 81}):
        with pytest.raises(BadRequest):
            W.definition(bad, shape="writeup", made="test")
    with pytest.raises(BadRequest):
        W.definition(FIELDS, shape="poem", made="test")


def test_own_and_library_widgets_show_on_the_bid_with_their_origin(bid, tmp_path):
    own = W.add_own(bid, W.definition(FIELDS, shape="writeup", made="test"))
    shared = W.add_to_library(bid, W.definition({**FIELDS, "title": "Shared"}, shape="writeup", made="test"))
    assert [(d["id"], d["origin"]) for d in W.on_bid(bid)] == [(own["id"], "bid"), (shared["id"], "library")]
    other = make_bid(tmp_path, MORE, name="b2")
    assert W.on_bid(other) == []  # a library widget shows only where it was added
    W.show_from_library(other, shared["id"])
    W.show_from_library(other, shared["id"])  # once
    assert W.card_ids(other) == [shared["id"]]
    with pytest.raises(NotFound):
        W.show_from_library(other, "wg_0000000000")


def test_changing_a_library_widget_changes_it_on_every_bid_and_raises_its_version(bid, tmp_path):
    shared = W.add_to_library(bid, W.definition(FIELDS, shape="writeup", made="test"))
    other = make_bid(tmp_path, MORE, name="b2")
    W.show_from_library(other, shared["id"])
    W.update(bid, shared["id"], {**FIELDS, "title": "All deadlines"})
    (seen,) = W.on_bid(other)
    assert seen["title"] == "All deadlines" and seen["version"] == 2


def test_only_a_portable_written_widget_moves_to_the_library(bid):
    own = W.add_own(bid, W.definition(FIELDS, shape="writeup", made="test"))
    with pytest.raises(BadRequest):
        W.move_to_library(bid, own["id"], W.scope_of({"fact_ids": ["f_d1"]}))
    moved = W.move_to_library(bid, own["id"], W.scope_of({"codes": ["D"]}))
    assert moved["origin"] == "library" and moved["version"] == 2 and moved["refresh"] == "on_open"
    assert [(d["id"], d["origin"]) for d in W.on_bid(bid)] == [(own["id"], "library")]  # same ID, same card
    with pytest.raises(BadRequest):
        W.move_to_library(bid, own["id"], W.scope_of({"codes": ["D"]}))


def test_taking_a_widget_off_a_bid_and_deleting_one_from_the_library(bid):
    own = W.add_own(bid, W.definition(FIELDS, shape="writeup", made="test"))
    shared = W.add_to_library(bid, W.definition(FIELDS, shape="writeup", made="test"))
    W.save_written(bid, own["id"], {"writeup_id": "w_0123456789"})
    W.remove(bid, own["id"])
    W.remove(bid, shared["id"])
    assert W.on_bid(bid) == [] and W.read_bid(bid)["written"] == {} and [d["id"] for d in W.read_library(bid.layout)] == [shared["id"]]
    W.show_from_library(bid, shared["id"])
    W.delete_from_library(bid.layout, shared["id"])
    assert W.on_bid(bid) == []  # gone from every bid that showed it
    with pytest.raises(NotFound):
        W.remove(bid, own["id"])


# --- the layout ----------------------------------------------------------------------------------------------------


def test_a_widget_is_a_card_in_the_shorter_column_and_dropped_when_taken_off(bid):
    v = L.read(bid.paths, ["wg_aaaaaaaaaa"])
    assert v["columns"][0][-1] == "wg_aaaaaaaaaa" and v["saved"] is False  # a tie: the left column
    L.save(bid.paths, [["wg_aaaaaaaaaa"], []], ["dates"], widgets=["wg_aaaaaaaaaa"])
    saved = L.read(bid.paths, ["wg_aaaaaaaaaa", "wg_bbbbbbbbbb"])
    assert saved["columns"][0][0] == "wg_aaaaaaaaaa" and "wg_bbbbbbbbbb" in [k for col in saved["columns"] for k in col]
    gone = L.read(bid.paths)  # taken off: dropped
    assert sorted(k for col in gone["columns"] for k in col) == sorted(k for k in L.CARDS if k != "dates")
    with pytest.raises(BadRequest):
        L.check([["wg_cccccccccc"], []], [], ["wg_aaaaaaaaaa"])


# --- DEFINE and REFINE ---------------------------------------------------------------------------------------------


async def test_define_proposes_a_title_a_task_and_a_scope_from_the_known_categories():
    model = widget_model(defined={**DEFINED, "codes": ["D", "NOPE"], "title": ""})
    got = await define(model, "  deadlines please ", MORE)
    assert got == {"title": "deadlines please", "about": DEFINED["about"],
                   "scope": {"codes": ["D"], "flags": [], "words": ["due"], "skip_levels": [], "without": [], "fact_ids": []},
                   "shape": "writeup", "columns": []}
    system, user = model.asked[0]
    assert "D: date (3 facts on this bid)" in user and user.endswith("REQUEST\ndeadlines please")
    assert "\nmandatory: the buyer requires it (1 fact on this bid)\n" in user  # the flags it may pick, with their counts


async def test_define_picks_facts_by_flag_when_the_request_names_what_it_marks():
    got = await define(widget_model(defined={**DEFINED, "codes": [], "words": [], "flags": ["mandatory", "nope"]}), "what we must do", MORE)
    assert got["scope"]["flags"] == ["mandatory"] and W.preview(got["scope"], MORE)["samples"][0]["fact_id"] == "f_d1"


async def test_refine_changes_the_scope_and_says_what_changed():
    model = widget_model()
    got = await refine(model, about="Deadlines", scope={"codes": ["D"], "words": ["due"], "fact_ids": ["f_d1"]}, said="not the questions one", facts=MORE)
    assert got["scope"]["without"] == ["questions"] and got["scope"]["fact_ids"] == [] and got["did"] == REFINED["did"]
    assert '"codes": ["D"], "flags": []' in model.asked[0][1] and "THE READER SAYS\nnot the questions one" in model.asked[0][1]
    assert "\npost-award: only the winner is bound by it" in model.asked[0][1]  # a correction can pick by flag too
    shown = model.asked[0][1].split("THE FACTS IT PICKS NOW ")[1].split("\n\nTHE READER SAYS")[0]
    assert shown.startswith("(3 of 3)\n") and "- Questions due March 1" in shown  # the facts its words pick, to keep their words


async def test_a_bad_answer_or_an_empty_request_is_refused():
    with pytest.raises(ValueError):
        json_object("no json here")
    with pytest.raises(ValueError):
        await define(widget_model(), " ", MORE)
    assert categories_block(MORE).splitlines()[0] == "B: buyer information (1 fact on this bid)"


# --- writing ------------------------------------------------------------------------------------------------------


async def written(svc, ledger, wid):
    svc.write(ledger, wid)
    await asyncio.wait_for(svc.wait_idle(), 5)
    return svc.one(ledger, wid)


async def test_a_widget_is_written_from_its_facts_and_goes_out_of_date_when_one_changes(bid):
    ledger, svc = Ledger(bid), WidgetService(widget_model())
    d = W.add_own(bid, W.definition(FIELDS, shape="writeup", made="test"))
    before = svc.one(ledger, d["id"])
    assert before["writeup_id"] == "" and before["fact_count"] == 3 and before["stale"] is False
    v = await written(svc, ledger, d["id"])
    assert v["writeup_id"].startswith("w_") and v["error"] is None and v["stale"] is False and v["writing"] is False
    assert bid.paths.writeup(v["writeup_id"]).is_file()  # stored where the chat's write-ups are
    ledger.edit_fact("f_d1", {"text": "Bids due March 4"}, "test", source="ui")
    assert svc.one(ledger, d["id"])["stale"] is True
    W.update(bid, d["id"], {**FIELDS, "title": "Due dates"})
    assert (await written(svc, ledger, d["id"]))["stale"] is False


async def test_a_failed_write_keeps_what_was_written_and_says_why(bid):
    ledger = Ledger(bid)
    d = W.add_own(bid, W.definition(FIELDS, shape="writeup", made="test"))
    first = await written(WidgetService(widget_model()), ledger, d["id"])
    failed = await written(WidgetService(widget_model(fail="plan")), ledger, d["id"])
    assert failed["writeup_id"] == first["writeup_id"] and "RuntimeError: the plan call failed" in failed["error"]
    empty = W.add_own(bid, W.definition({**FIELDS, "scope": {"words": ["nothing matches this"]}}, shape="writeup", made="test"))
    assert (await written(WidgetService(widget_model()), ledger, empty["id"]))["error"] == "no fact fits this widget: change what it uses"


async def test_a_pinned_widget_keeps_what_the_chat_wrote_and_a_chart_is_not_written_again(bid):
    ledger, svc = Ledger(bid), WidgetService(widget_model())
    v = svc.pin(ledger, fields={"title": "Chart", "about": "A chart", "scope": {"fact_ids": ["f_d1"]}}, shape="chart", made="Pinned",
                kept={"chart_id": "c_0123456789", "writeup_id": ""})
    assert v["chart_id"] == "c_0123456789" and v["refresh"] == "by_hand" and v["fact_count"] == 1 and v["stale"] is False
    with pytest.raises(BadRequest):
        svc.write(ledger, v["id"])


class Paused:
    """The widget model, but its first call waits until the test lets it go: a write that is still running."""

    def __init__(self) -> None:
        self.model, self.go, self.started = widget_model(), asyncio.Event(), asyncio.Event()

    async def ask(self, system, user, purpose="", *, effort=None):
        if not self.started.is_set():
            self.started.set()
            await self.go.wait()
        return await self.model.ask(system, user, purpose, effort=effort)


async def test_a_widget_asked_for_while_it_is_being_written_is_written_again_after(bid):
    paused = Paused()
    ledger, svc = Ledger(bid), WidgetService(paused)
    d = W.add_own(bid, W.definition(FIELDS, shape="writeup", made="test"))
    svc.write(ledger, d["id"])
    await asyncio.wait_for(paused.started.wait(), 5)  # the first write is running
    svc.write(ledger, d["id"])  # asked again: it may have started from what changed since
    paused.go.set()
    await asyncio.wait_for(svc.wait_idle(), 5)
    assert sum(system == PLAN_SYSTEM for system, _ in paused.model.asked) == 2 and svc.one(ledger, d["id"])["writing"] is False
