"""Stored results of the Overview cards (`widgets.json`, `written`)."""

from __future__ import annotations

import json

import pytest
from ledger_kit import MORE, make_bid

from fact_extractor.ledger import BadRequest
from fact_extractor.store import write_json
from fact_extractor.summaries import card_results as R
from fact_extractor.summaries import widgets as W
from fact_extractor.summaries.answer_hash import inputs_for


@pytest.fixture
def bid(tmp_path):  # noqa: ANN001, ANN201
    return make_bid(tmp_path, MORE)


def result(answer: str = "Due [[source:f_d1]]", **kw) -> R.CardResult:  # noqa: ANN003
    inputs = inputs_for(["f_d1"], {"f_d1": {"fact_id": "f_d1", "text": "t"}}, documents=["d1:a"], prompt="prompt")
    base = dict(run_id="run_1", reason="by_hand", answer=answer, cited=("f_d1",), inputs=inputs, hash=inputs.digest(),
                unchecked=("EUR 5",), steps=({"tool": "search"},), planning="look", started_at="a", finished_at="b",
                cost=0.01, log="cards/dates.jsonl")
    return R.CardResult(**{**base, **kw})  # type: ignore[arg-type]


def test_a_result_is_stored_and_read_back_whole(bid) -> None:  # noqa: ANN001
    assert R.read_all(bid) == {} and R.read_result(bid, "dates") is None
    r = result()
    R.save_result(bid, "dates", r)
    assert R.read_result(bid, "dates") == r
    assert list(R.read_all(bid)) == ["dates"]
    R.save_result(bid, "dates", result("Newer", run_id="run_2", error="boom"))
    assert R.read_result(bid, "dates").answer == "Newer" and R.read_result(bid, "dates").error == "boom"  # type: ignore[union-attr]
    R.clear_result(bid, "dates")
    assert R.read_result(bid, "dates") is None


def test_the_file_keeps_the_keys_an_older_version_kept_there(bid) -> None:  # noqa: ANN001
    write_json(bid.paths.widgets, {"own": [{"id": "wg_0123456789"}], "from_library": ["wg_abcdef0123"], "written": {}})
    R.save_result(bid, "gates", result())
    data = json.loads(bid.paths.widgets.read_text())
    assert data["own"] == [{"id": "wg_0123456789"}] and data["from_library"] == ["wg_abcdef0123"]
    assert set(data["written"]) == {"gates"} and data["written"]["gates"]["log"] == "cards/dates.jsonl"
    assert R.log_file("gates") == "cards/gates.jsonl"


def test_an_old_widget_entry_is_not_an_answer(bid) -> None:  # noqa: ANN001
    write_json(bid.paths.widgets, {"written": {"wg_0123456789": {"shape": "writeup", "text": "old", "generated_at": "x"}}})
    R.save_result(bid, "dates", result())
    assert list(R.read_all(bid)) == ["dates"]
    assert R.CardResult.from_json({"text": "old", "generated_at": "x"}) is None
    assert R.CardResult.from_json({"run_id": "r", "reason": "bogus"}) is None


def test_a_card_id_is_checked(bid) -> None:  # noqa: ANN001
    for bad in ("", "Dates", "a/b", "../x", "1a", "x" * 41):
        with pytest.raises(BadRequest):
            R.save_result(bid, bad, result())
    with pytest.raises(ValueError):
        result(reason="whenever")


def test_a_system_card_has_a_prompt_the_bid_can_replace_and_reset(bid) -> None:  # noqa: ANN001
    assert R.prompt_override(bid, "gates") == ""
    R.save_result(bid, "gates", result())
    R.set_prompt(bid, "gates", "  My own words  ")
    assert R.prompt_override(bid, "gates") == "My own words"
    R.save_result(bid, "gates", result("Again"))  # a new run keeps the override
    assert R.prompt_override(bid, "gates") == "My own words"
    R.clear_result(bid, "gates")
    assert R.prompt_override(bid, "gates") == "My own words" and R.read_result(bid, "gates") is None
    R.reset_prompt(bid, "gates")
    assert R.prompt_override(bid, "gates") == "" and "gates" not in json.loads(bid.paths.widgets.read_text())["written"]
    R.reset_prompt(bid, "gates")  # nothing to do


def test_only_a_system_card_can_be_overridden_and_the_prompt_is_checked(bid) -> None:  # noqa: ANN001
    for card, text in (("buyer_told", "x"), ("outline", "x"), ("gates", "  "), ("gates", "x" * 4001)):
        with pytest.raises(BadRequest):
            R.set_prompt(bid, card, text)


def test_the_cards_of_a_bid_are_the_system_cards_the_added_ones_and_the_outline_card(bid) -> None:  # noqa: ANN001
    assert [c.id for c in R.cards_of(bid)][-1] == "outline" and [c.id for c in R.cards_of(bid)][:8] == list(R.SYSTEM_IDS)
    added = R.add_card(bid, "  My   risks ", " List the risks. ")
    assert (added.title, added.prompt, added.kind, added.version) == ("My risks", "List the risks.", "reader", 1)
    assert added.id.startswith("rc_") and [c.id for c in R.cards_of(bid)][-2:] == [added.id, "outline"]
    R.set_prompt(bid, "gates", "My gates")
    assert R.card_of(bid, "gates").prompt == "My gates" and R.card_of(bid, "nope") is None
    again = R.add_card(bid, "Forms", "List the forms.", kind="suggested", card_id="forms")
    assert again.id == "forms" and R.card_of(bid, "forms").kind == "suggested"
    with pytest.raises(BadRequest, match="already has a card forms"):
        R.add_card(bid, "Forms", "x", kind="suggested", card_id="forms")
    with pytest.raises(BadRequest, match="kind"):
        R.add_card(bid, "t", "p", kind="system")


def test_an_added_card_can_be_edited_and_deleted_with_its_result_and_a_system_card_cannot(bid) -> None:  # noqa: ANN001
    card = R.add_card(bid, "Risks", "List the risks.")
    R.save_result(bid, card.id, result())
    R.edit_card(bid, card.id, title="Price risks", prompt="List the price risks.")
    assert (R.card_of(bid, card.id).title, R.card_of(bid, card.id).prompt) == ("Price risks", "List the price risks.")
    assert R.read_result(bid, card.id) is not None  # an edit keeps the answer: it is stale by its hash, not removed
    with pytest.raises(BadRequest, match="not a card added to this bid"):
        R.edit_card(bid, "gates", prompt="x")
    with pytest.raises(BadRequest, match="system card"):
        R.delete_card(bid, "gates")
    with pytest.raises(BadRequest, match="system card"):
        R.delete_card(bid, "outline")
    R.delete_card(bid, card.id)
    assert R.card_of(bid, card.id) is None and R.read_result(bid, card.id) is None
    with pytest.raises(BadRequest, match="not a card added"):
        R.delete_card(bid, card.id)


def test_the_outline_card_is_on_the_overview_only_once_added_and_comes_off_again(bid) -> None:  # noqa: ANN001
    from fact_extractor.summaries import widgets as W

    assert not R.outline_on(bid) and "outline" not in W.card_ids(bid) and R.card_of(bid, "outline") is not None  # listed, not placed
    assert R.add_outline(bid).id == "outline" and R.outline_on(bid) and "outline" in W.card_ids(bid)
    with pytest.raises(BadRequest, match="already has the Response outline card"):
        R.add_outline(bid)
    assert [c.id for c in R.cards_of(bid)].count("outline") == 1  # stored once, still the one mirror card
    R.remove_outline(bid)
    assert not R.outline_on(bid) and "outline" not in W.card_ids(bid)
    with pytest.raises(BadRequest, match="no Response outline card"):
        R.remove_outline(bid)
