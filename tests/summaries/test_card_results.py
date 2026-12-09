"""Stored results of the Overview cards (`widgets.json`, `written`)."""

from __future__ import annotations

import json

import pytest
from ledger_kit import MORE, make_bid

from fact_extractor.ledger import BadRequest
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


def test_the_file_keeps_what_the_widgets_code_keeps_there(bid) -> None:  # noqa: ANN001
    W.write_bid(bid, {"own": [{"id": "wg_0123456789"}], "from_library": ["wg_abcdef0123"], "written": {}})
    R.save_result(bid, "gates", result())
    data = json.loads(bid.paths.widgets.read_text())
    assert data["own"] == [{"id": "wg_0123456789"}] and data["from_library"] == ["wg_abcdef0123"]
    assert set(data["written"]) == {"gates"} and data["written"]["gates"]["log"] == "cards/dates.jsonl"
    assert R.log_file("gates") == "cards/gates.jsonl"


def test_an_old_widget_entry_is_not_an_answer(bid) -> None:  # noqa: ANN001
    W.save_written(bid, "wg_0123456789", {"shape": "writeup", "text": "old", "generated_at": "x"})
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
