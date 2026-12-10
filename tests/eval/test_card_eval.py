"""eval/card_eval.py: cards written on a copy of a bid by the real card runner against a scripted model, and scored. No API call is
ever made."""

import json

import pytest
from cardkit import CardChat
from chatkit import NO_COMPOSE, ScriptedChat
from ledger_kit import MORE, make_bid

from fact_extractor.chat import chat
from fact_extractor.chat.holder import ModelHolder
from fact_extractor.eval import card_eval as E
from fact_extractor.llm import Scripted
from fact_extractor.summaries import card_results as cr
from fact_extractor.summaries.answer_hash import inputs_for
from fact_extractor.summaries.card_defs import BY_ID

BUYER = BY_ID["buyer"].prompt
DATES = BY_ID["dates"].prompt
CHANGED = BY_ID["changed"].prompt
CUSTOM = "What total budget has the buyer set?"

CASES = f"""
bid: b1
cases:
  - id: buyer-ok
    kind: buyer
    card: buyer
    expect: {{status: done, cites: [f_b1], answer: [County], not_answer: [Town], unchecked: none}}
  - id: buyer-wrong
    kind: buyer
    card: buyer
    expect: {{cites: [f_d1], cites_any: [f_d2, f_d3], not_answer: [County], answer: ["^Nothing"], blocks: [calendar], calls: [calendar], no_calls: [search]}}
  - id: dates-figure
    kind: dates
    card: dates
    expect: {{unchecked: none}}
  - id: accepted-suggestion
    kind: changed
    card: changed
    expect: {{answer: [moved]}}
  - id: custom-not-stated
    kind: not_stated
    title: Total budget
    prompt: "{CUSTOM}"
    expect: {{answer: ["do(es)? not state"], cites: []}}
"""
ANSWERS = {BUYER: "The buyer is the County [f_b1].",
           DATES: "Proposals are due in 2027 [f_d1].",
           CHANGED: "The date moved [f_d1] [f_d2].",
           CUSTOM: "The documents do not state a budget."}
SETTINGS = NO_COMPOSE


@pytest.fixture
def store(tmp_path):
    make_bid(tmp_path, MORE, name="b1")
    return tmp_path / "runs"


def cases_file(tmp_path, body=CASES):
    path = tmp_path / "cases.yaml"
    path.write_text(body)
    return path


def models(model):
    return E.Models(chat, ModelHolder(Scripted()), model)


async def test_every_case_is_written_on_a_copy_and_scored_by_what_the_card_shows(tmp_path, store):
    out = tmp_path / "out"
    seen = []
    results = await E.run(store, cases_file(tmp_path), SETTINGS, options=E.RunOptions(out=out), models=models(CardChat(ANSWERS)),
                          on_result=seen.append)
    assert [(r.case, r.passed) for r in results] == [("buyer-ok", True), ("buyer-wrong", False), ("dates-figure", False),
                                                     ("accepted-suggestion", True), ("custom-not-stated", True)]
    assert seen == results and results[0].cited == ["f_b1"] and results[0].status == "done"
    assert results[1].failed == ["the answer does not match '^Nothing'", "the answer matches 'County'", "fact f_d1 is not cited",
                                 "none of f_d2, f_d3 is cited", "no calendar block in the answer", "the tool calendar was not called"]
    assert len(results[2].failed) == 1 and results[2].failed[0].startswith("1 prose lines have a figure no cited fact states")
    assert results[3].card == "changed" and results[4].card.startswith("rc_")
    assert cr.read_all(make_bid_of(store)) == {}  # the stored bid was not touched
    assert [r["case"] for r in json.loads((out / "results.json").read_text())] == [r.case for r in results]
    text = E.report(results)
    assert text.startswith("3/5 passed") and "noisy" in text and "WHAT FAILED" in text
    assert (out / "report.txt").read_text() == text + "\n"


def make_bid_of(store):
    from fact_extractor.bid.manifest import Bid
    from fact_extractor.store import Layout

    return Bid(Layout(store), "b1")


async def test_the_cards_earlier_answer_is_not_scored_and_a_card_that_fails_is_failed(tmp_path, store):
    stored = make_bid_of(store)
    cr.save_result(stored, "buyer", cr.CardResult("r0", "by_hand", "OLD ANSWER [f_b1]", ("f_b1",), inputs_for((), {}, documents=(), prompt=""), "h"))
    body = """
bid: b1
cases:
  - {id: fails-as-expected, kind: buyer, card: buyer, expect: {status: failed, answer: [OLD]}}
  - {id: fails-unannounced, kind: buyer, card: buyer, expect: {}}
"""
    first, second = await E.run(store, cases_file(tmp_path, body), SETTINGS, models=models(ScriptedChat(RuntimeError("boom"), RuntimeError("boom"))))
    assert first.status == "failed" and first.answer == "" and "boom" in first.error
    assert first.failed == ["the answer does not match 'OLD'"]  # the copy's earlier answer was dropped, not scored
    assert second.failed == ["the card ended failed, expected done"] and not second.passed
    assert cr.read_all(stored)["buyer"].answer == "OLD ANSWER [f_b1]"


async def test_only_picks_cases_by_id_or_kind_and_one_runs_at_a_time(tmp_path, store):
    model = CardChat(ANSWERS)
    results = await E.run(store, cases_file(tmp_path), SETTINGS, options=E.RunOptions(only=["buyer"]), models=models(model))
    assert [r.case for r in results] == ["buyer-ok", "buyer-wrong"] and model.most_active == 1
    assert [r.case for r in await E.run(store, cases_file(tmp_path), SETTINGS, options=E.RunOptions(only=["dates-figure"]),
                                        models=models(model))] == ["dates-figure"]


async def test_a_case_that_names_a_fact_the_bid_lacks_stops_the_run_before_any_model_call(tmp_path, store):
    body = "bid: b1\ncases:\n  - {id: gone, kind: buyer, card: buyer, expect: {cites: [f_zzz], cites_any: [f_b1, f_yyy]}}\n"
    path, model = cases_file(tmp_path, body), CardChat()
    with pytest.raises(E.CaseError) as e:
        await E.run(store, path, SETTINGS, models=models(model))
    assert "1 of 1 cases cannot be run" in str(e.value) and "no fact f_zzz; no fact f_yyy" in str(e.value) and not model.chat_calls
    lines, bad = E.listing(store, path)
    assert bad == 1 and "UNRESOLVED: no fact f_zzz" in lines and "1 cases for bid b1" in lines


def test_listing_shows_every_case_with_its_card_and_makes_no_model_call(tmp_path, store):
    lines, bad = E.listing(store, cases_file(tmp_path))
    assert bad == 0 and lines.splitlines()[0] == "5 cases for bid b1"
    assert "buyer-ok" in lines and "custom: Total budget" in lines and "UNRESOLVED" not in lines


def test_a_cases_file_is_checked_when_it_is_loaded(tmp_path):
    def broken(body):
        with pytest.raises(E.CaseError) as e:
            E.load(cases_file(tmp_path, "bid: b1\ncases:\n" + body))
        return str(e.value)

    assert "lacks kind" in broken("  - {id: x, card: buyer}")
    assert "two cases are named x" in broken("  - {id: x, kind: k, card: buyer}\n  - {id: x, kind: k, card: buyer}")
    assert "unknown key says" in broken("  - {id: x, kind: k, card: buyer, says: hi}")
    assert "not both and not neither" in broken("  - {id: x, kind: k}")
    assert "not both and not neither" in broken("  - {id: x, kind: k, card: buyer, prompt: hi, title: t}")
    assert "'nope' is not a card that is written" in broken("  - {id: x, kind: k, card: nope}")
    assert "'outline' is not a card that is written" in broken("  - {id: x, kind: k, card: outline}")
    assert "needs a `title`" in broken("  - {id: x, kind: k, prompt: hi}")
    assert "unknown expectation nothing" in broken("  - {id: x, kind: k, card: buyer, expect: {nothing: 1}}")
    assert "status must be one of done, failed" in broken("  - {id: x, kind: k, card: buyer, expect: {status: maybe}}")
    assert "unchecked must be `none`" in broken("  - {id: x, kind: k, card: buyer, expect: {unchecked: some}}")
    assert "blocks are table" in broken("  - {id: x, kind: k, card: buyer, expect: {blocks: [map]}}")
    assert "max_cost is a number" in broken("  - {id: x, kind: k, card: buyer, expect: {max_cost: cheap}}")
    assert "is not a pattern" in broken("  - {id: x, kind: k, card: buyer, expect: {answer: ['(']}}")
    with pytest.raises(E.CaseError):
        E.load(cases_file(tmp_path, "cases: []"))


def test_the_cost_and_the_tools_are_checked_from_the_result():
    res = E.Result("c", "k", status="done", answer="x", calls=["search", "table"], cost_usd=0.05)
    assert E.check({"calls": ["table"], "no_calls": ["calendar"], "max_cost": 0.1}, res) == []
    assert E.check({"no_calls": ["table"], "max_cost": 0.01}, res) == ["the tool table was called", "the card cost $0.0500, over $0.01"]


def test_the_shipped_cases_load_and_each_names_one_behaviour():
    bid, found = E.load("evals/cards/durham.yaml")
    assert bid == "durham" and len(found) == 6 and len({c.id for c in found}) == 6
    assert any(c.prompt for c in found) and any(c.expect.get("blocks") for c in found) and any(c.expect.get("answer") for c in found)
