"""The whole outline run on a made-up bid with a model that answers from what it is shown: the record, the asks again, the refusals,
the progress lines and the counts. No real model is called."""

from __future__ import annotations

import pytest
from runkit import LEFT_OUT, bid, bot, outline_of, place_answer, structure_answer

from fact_extractor.domain.records import recs, strs, sub, text
from fact_extractor.outline import OutlineError
from fact_extractor.outline.gather import LABEL
from fact_extractor.outline.stored import store_outline, stored_outline
from fact_extractor.outline.texts import PLACE, STRUCTURE

FIELDS = ["about", "created", "built_from", "model", "parts", "groups", "not_parts", "items", "totals", "questions", "repair", "faults", "calls",
          "prescribed", "markdown"]


def adds_up(record) -> None:
    for lst in LABEL:
        t = record["totals"][lst]
        assert sum(v for k, v in t.items() if k != "total") == t["total"], (lst, t)
        assert t["total"] == sum(1 for i in record["items"] if i["list"] == lst)


async def test_a_clean_run_gives_the_record_with_every_item_accounted_for(tmp_path):
    record = await outline_of(bot(), tmp_path)
    assert list(record) == FIELDS and "id" not in record
    assert record["about"] == "the whole response" and record["model"] == "" and len(record["built_from"]) == 16
    assert [(p["key"], p["title"], p["kind"], p["proposed"], p["group"]) for p in record["parts"]] == [
        ("S1", "3 Technical", "section", False, ""), ("S2", "4 Management", "section", False, ""), ("S3", "Form P Price form", "section", False, "")]
    s1 = record["parts"][0]
    assert s1["items"] == ["R1", "R2", "R3", "R4", "R6", "R7", "C1", "C2", "G1", "G2", "G3"] and record["parts"][1]["items"] == []
    assert s1["limit"] == "" and set(s1) == {"key", "title", "kind", "proposed", "limit", "group", "buyer_words", "returned_as", "items", "rules",
                                             "plan", "plan_faults"}
    assert sub(s1, "plan")["what_it_is"] == "A part" and s1["plan_faults"] == [] and record["parts"][1]["plan"]["items"] == []
    left = next(i for i in record["items"] if i["label"] == LEFT_OUT)
    assert (left["places"], left["status"], left["where"], left["reason"]) == ([], "left out", "left_out", "it is not about the response")
    assert {i["where"] for i in record["items"] if i["label"] != LEFT_OUT} == {"in_parts"}
    assert record["totals"]["requirement"] == {"total": 7, "in_parts": 6, "group": 0, "whole": 0, "left_out": 1, "no_response": 0, "not_criteria": 0, "not_placed": 0}
    adds_up(record)
    assert record["calls"] == {"2-structure": 1, "3-place": 1, "4b-review": 2, "5-plan": 3} and record["questions"] == []
    assert record["repair"]["findings"] == [] and "counts" not in record["repair"]
    assert record["markdown"].startswith("# Outline for the whole response\n") and "## Left out\n- R5 (" in record["markdown"]
    assert [f["step"] for f in record["faults"]] == ["1b-find"] * 3  # the made-up bid has no document lines for the cited parts to point at


async def test_a_record_can_be_stored_and_read_back(tmp_path):
    ledger, _ = bid(tmp_path)
    record = await outline_of(bot(), tmp_path)
    made = store_outline(ledger.bid.paths, record)
    assert stored_outline(ledger.bid.paths, text(made, "id")) == made


async def test_progress_lines_are_said_in_order(tmp_path):
    said: list[str] = []
    await outline_of(bot(), tmp_path, progress=said.append)
    assert said == ["Reading the bid: 12 items to place", "Finding the parts of the response", "Placing 10 items in 3 parts", "Checking the outline",
                    "Writing what goes in each of the 3 parts", "Putting the outline together"]


async def test_a_faulty_structure_answer_is_asked_again_once_with_what_was_wrong(tmp_path):
    def structure(user, n):
        return {**structure_answer(user), "source": "nobody"} if n == 1 else structure_answer(user)

    model = bot(structure=structure)
    record = await outline_of(model, tmp_path)
    asked = [u for s, u in model.asked if s == STRUCTURE]
    assert len(asked) == 2 and asked[1].startswith(asked[0]) and "YOUR EARLIER ANSWER" in asked[1]
    assert "source 'nobody' is not buyer, customer or proposed" in asked[1].split("FAULTS IN YOUR EARLIER ANSWER")[1]
    assert record["calls"]["2-structure"] == 2
    assert [f["fault"] for f in record["faults"] if f["step"] == "2-structure"] == ["first pass: source 'nobody' is not buyer, customer or proposed"]
    adds_up(record)


@pytest.mark.parametrize(("answer", "problem"), [("not json at all", "the structure call gave nothing usable"),
                                                 ({"parts": []}, "there is no list of parts")], ids=["not JSON", "no parts"])
async def test_a_structure_that_fails_twice_stops_the_run_with_the_first_problems(tmp_path, answer, problem):
    model = bot(structure=lambda user, n: answer)
    with pytest.raises(OutlineError) as e:
        await outline_of(model, tmp_path)
    assert str(e.value) == f"the outline could not be made: {problem}"
    assert [s for s, _ in model.asked].count(STRUCTURE) == 2
    assert not any(s == PLACE for s, _ in model.asked)  # nothing was placed


async def test_an_item_the_model_does_not_answer_is_asked_again_and_counted_as_not_placed_when_it_stays_unanswered(tmp_path):
    model = bot(place=lambda user, n: place_answer(user, skip=("R2",)))
    record = await outline_of(model, tmp_path)
    again = [u for s, u in model.asked if s == PLACE][1]
    assert "R2: not answered" in again and "R1 |" not in again.split("ITEMS (label")[1]  # only the faulty label is asked again
    assert record["calls"]["3-place"] == 2
    assert {"step": "4-check", "fault": "first pass: not answered x1"} in record["faults"]
    r2 = next(i for i in record["items"] if i["label"] == "R2")
    assert (r2["where"], r2["places"], r2["status"]) == ("not_placed", [], "")
    assert record["totals"]["requirement"]["not_placed"] == 1
    adds_up(record)


async def test_an_internal_fact_in_a_prompt_stops_the_run_before_any_call(tmp_path):
    model = bot()
    with pytest.raises(OutlineError, match="an internal fact is in a prompt: A requirement the buyer said on a call"):
        await outline_of(model, tmp_path, about="A requirement the buyer said on a call")
    assert model.asked == []


async def test_the_outline_holds_nothing_of_the_internal_facts(tmp_path):
    record = await outline_of(bot(), tmp_path)
    assert "said on a call" not in str(record) and not any(strs(i, "fact_ids") == ["f_r5"] for i in recs(record, "items"))
