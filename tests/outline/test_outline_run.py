"""The whole outline run on a made-up bid with a model that answers from what it is shown: the record, the asks again, the refusals,
the progress lines and the counts. No real model is called."""

from __future__ import annotations

import pytest
from runkit import LEFT_OUT, bid, bot, outline_of, place_answer, plan_answer, structure_answer

from fact_extractor.domain.records import recs, strs, sub, text
from fact_extractor.outline import OutlineError
from fact_extractor.outline.gather import LABEL
from fact_extractor.outline.stored import store_outline, stored_outline
from fact_extractor.outline.texts import PLACE, PLAN, STRUCTURE

FIELDS = ["about", "created", "built_from", "model", "parts", "groups", "not_parts", "returned_as", "items", "due", "totals", "questions", "repair", "faults", "calls",
          "prescribed", "answers", "answered_from", "resume", "markdown"]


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
    assert s1["limit"] == "" and set(s1) == {"key", "title", "kind", "proposed", "limit", "from", "group", "buyer_words", "returned_as", "items", "rules",
                                             "plan", "plan_faults"}
    assert sub(s1, "plan")["what_it_is"] == "A part" and s1["plan_faults"] == [] and record["parts"][1]["plan"]["items"] == []
    assert [p["from"] for p in record["parts"]] == [["P1"], ["P2"], ["P3"]] and record["returned_as"] == []
    found = record["prescribed"]["found"]
    assert [q["label"] for q in found] == ["P1", "P2", "P3"] and record["prescribed"]["parts"] == 3 and "title" in found[0]
    before, after = record["repair"]["before"], record["repair"]["after"]
    assert [p["key"] for p in before["parts"]] == [p["key"] for p in after["parts"]] == ["S1", "S2", "S3"]
    assert set(after) == {"parts", "returned_as", "not_parts", "groups", "criteria_whole", "placements"} and after["placements"]["R1"]["places"] == ["S1"]
    left = next(i for i in record["items"] if i["label"] == LEFT_OUT)
    assert (left["places"], left["status"], left["where"], left["reason"]) == ([], "left out", "left_out", "it is not about the response")
    assert {i["where"] for i in record["items"] if i["label"] != LEFT_OUT} == {"in_parts"}
    assert record["totals"]["requirement"] == {"total": 7, "in_parts": 6, "group": 0, "whole": 0, "left_out": 1, "no_response": 0, "sending": 0, "not_criteria": 0, "not_placed": 0}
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


def _loses_r1(user):
    """A plan of the first part that leaves out the item R1."""
    ans = plan_answer(user)
    ans["items"] = [r for r in ans["items"] if r["label"] != "R1"]
    return ans


def _is_first_ask_of_s1(user):
    return user.split("\n")[1].startswith("S1 | ") and "YOUR EARLIER ANSWER" not in user


def _plan_asks(model, key="S1"):
    """What the model was sent to plan one part: the part is the second line of the input."""
    return [u for s, u in model.asked if s == PLAN and u.split("\n")[1].startswith(f"{key} | ")]


async def test_a_plan_that_loses_an_item_is_asked_again_once_and_the_second_answer_is_kept(tmp_path):
    model = bot(plan=lambda user, n: _loses_r1(user) if _is_first_ask_of_s1(user) else plan_answer(user))
    record = await outline_of(model, tmp_path)
    asked = _plan_asks(model)
    assert len(asked) == 2 and asked[1].startswith(asked[0]) and "YOUR EARLIER ANSWER" in asked[1]
    assert "items omitted from 'items': R1" in asked[1].split("FAULTS IN YOUR EARLIER ANSWER")[1]
    s1 = record["parts"][0]
    assert s1["plan_faults"] == [] and [r["label"] for r in s1["plan"]["items"]].count("R1") == 1
    assert [f["fault"] for f in record["faults"] if f["step"] == "5-plan-S1"] == ["first pass: items omitted from 'items': R1"]
    assert record["calls"]["5-plan"] == 4
    adds_up(record)


async def test_a_plan_that_is_still_faulty_after_the_second_ask_keeps_its_faults(tmp_path):
    model = bot(plan=lambda user, n: _loses_r1(user) if user.split("\n")[1].startswith("S1 | ") else plan_answer(user))
    record = await outline_of(model, tmp_path)
    assert len(_plan_asks(model)) == 2
    assert record["parts"][0]["plan_faults"] == ["items omitted from 'items': R1"]
    assert [f["fault"] for f in record["faults"] if f["step"] == "5-plan-S1"] == ["first pass: items omitted from 'items': R1",
                                                                                   "items omitted from 'items': R1"]


async def test_a_plan_with_no_answer_is_asked_again_and_a_clean_plan_is_asked_once(tmp_path):
    model = bot(plan=lambda user, n: "not json" if _is_first_ask_of_s1(user) else plan_answer(user))
    record = await outline_of(model, tmp_path)
    assert len(_plan_asks(model)) == 2 and record["parts"][0]["plan_faults"] == []
    clean = _plan_asks(model, "S2")
    assert len(clean) == 1 and "YOUR EARLIER ANSWER" not in clean[0]
    assert "(empty)" not in _plan_asks(model)[1] and "not json" in _plan_asks(model)[1]
    assert [f["fault"] for f in record["faults"] if f["step"] == "5-plan-S1"][1:] == ["first pass: the call gave nothing usable"]


async def test_an_internal_fact_in_a_prompt_stops_the_run_before_any_call(tmp_path):
    model = bot()
    with pytest.raises(OutlineError, match="an internal fact is in a prompt: A requirement the buyer said on a call"):
        await outline_of(model, tmp_path, about="A requirement the buyer said on a call")
    assert model.asked == []


async def test_the_outline_holds_nothing_of_the_internal_facts(tmp_path):
    record = await outline_of(bot(), tmp_path)
    assert "said on a call" not in str(record) and not any(strs(i, "fact_ids") == ["f_r5"] for i in recs(record, "items"))


def sending_for_r5(user: str, n: int):
    ans = place_answer(user)
    for row in ans["placements"]:
        if row["label"] == LEFT_OUT:
            row.update(status="sending", reason="the files and how they are sent")
    return ans


async def test_an_item_for_sending_is_counted_and_written_in_its_own_block(tmp_path):
    record = await outline_of(bot(place=sending_for_r5), tmp_path)
    item = next(i for i in record["items"] if i["label"] == LEFT_OUT)
    assert (item["places"], item["status"], item["where"], item["reason"]) == ([], "sending", "sending", "the files and how they are sent")
    assert record["totals"]["requirement"]["sending"] == 1 and record["totals"]["requirement"]["left_out"] == 0
    assert all(t["sending"] == 0 for k, t in record["totals"].items() if k != "requirement")
    adds_up(record)
    assert "## Packaging and sending\n- R5 (" in record["markdown"] and "## Left out\n\n" in record["markdown"] and record["due"] is None
