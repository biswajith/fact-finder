"""The whole outline run on a made-up bid with a model that answers from what it is shown: the record, the asks again, the refusals,
the progress lines and the counts. No real model is called."""

from __future__ import annotations

import json
import re
from types import SimpleNamespace

import pytest
from outlinekit import TEAM_DUE
from runkit import FORM_PURPOSE, LEFT_OUT, bid, bot, outline_of, place_answer, rich_bot, rich_outline, structure_answer
from stepkit import small

from fact_extractor.domain.records import recs, strs
from fact_extractor.outline import OutlineError
from fact_extractor.outline.gather import LABEL
from fact_extractor.outline.asking import Asker, step_line
from fact_extractor.llm.scripted import Scripted
from fact_extractor.outline.run import STAGES, drafted_run, items_info, make_outline, plan_parts
from fact_extractor.outline.texts import PLACE, PLAN, REPAIR, STRUCTURE

FIELDS = ["version", "about", "created", "built_from", "model", "parts", "groups", "not_parts", "returned_as", "items", "due", "totals", "questions", "repair", "faults", "calls", "timings",
          "prescribed", "owners", "answers", "answered_from", "instructions", "resume", "markdown"]


def adds_up(record) -> None:
    for lst in LABEL:
        t = record["totals"][lst]
        assert sum(v for k, v in t.items() if k != "total") == t["total"], (lst, t)
        assert t["total"] == sum(1 for i in record["items"] if i["list"] == lst)


async def test_a_clean_run_gives_the_record_with_every_item_accounted_for(tmp_path):
    record = await outline_of(bot(), tmp_path)
    assert list(record) == FIELDS and "id" not in record and record["version"] == 3 and record["instructions"] == []
    assert record["about"] == "the whole response" and record["model"] == "" and len(record["built_from"]) == 16
    assert [(p["key"], p["title"], p["kind"], p["proposed"], p["group"]) for p in record["parts"]] == [
        ("S1", "3 Technical", "section", False, ""), ("S2", "4 Management", "section", False, ""), ("S3", "Form P Price form", "section", False, "")]
    s1 = record["parts"][0]
    assert s1["items"] == ["R1", "R3", "R4", "R6", "R7", "G1", "G2", "G3"] and s1["criteria"] == ["C1", "C2"] and s1["also"] == []
    assert record["parts"][1]["items"] == []
    assert s1["limit"] == "" and list(s1) == ["key", "title", "kind", "proposed", "limit", "from", "group", "buyer_words", "purpose", "tables",
                                              "returned_as", "returned_purpose", "items", "also", "criteria", "rules", "owner", "reviewer", "budget", "due", "status"]
    assert not any(k in p for p in record["parts"] for k in ("plan", "plan_faults", "guidance"))  # the proposal outline plans no part
    assert [p["from"] for p in record["parts"]] == [["P1"], ["P2"], ["P3"]] and record["returned_as"] == []
    found = record["prescribed"]["found"]
    assert [q["label"] for q in found] == ["P1", "P2", "P3"] and record["prescribed"]["parts"] == 3 and "title" in found[0]
    before, after = record["repair"]["before"], record["repair"]["after"]
    assert [p["key"] for p in before["parts"]] == [p["key"] for p in after["parts"]] == ["S1", "S2", "S3"]
    assert set(after) == {"parts", "returned_as", "not_parts", "groups", "placements"}
    assert after["placements"]["R1"] == {"places": ["S1"], "main": "S1", "status": "", "reason": ""} and "R2" not in after["placements"]
    left = next(i for i in record["items"] if i["label"] == LEFT_OUT)
    assert (left["places"], left["main"], left["status"], left["where"], left["reason"]) == ([], "", "left out", "left_out", "it is not about the response")
    assert list(left) == ["label", "key", "list", "text", "fact_ids", "heading", "places", "main", "status", "reason", "where", "same_as"]
    assert {i["where"] for i in record["items"] if i["label"] != LEFT_OUT} == {"in_parts"}
    assert record["totals"]["requirement"] == {"total": 7, "in_parts": 6, "group": 0, "whole": 0, "left_out": 1, "no_response": 0, "sending": 0, "not_criteria": 0, "not_placed": 0}
    adds_up(record)
    assert record["calls"] == {"2-structure": 1, "3-place": 2, "4b-review": 2} and record["questions"] == []
    assert record["repair"]["findings"] == [] and "counts" not in record["repair"]
    assert record["markdown"].startswith("# Outline for the whole response\n") and "## Left out\n- R5 (" in record["markdown"]
    assert [f["step"] for f in record["faults"]] == ["1b-find"] * 3  # the made-up bid has no document lines for the cited parts to point at


async def test_progress_lines_are_said_in_order_as_numbered_steps_each_with_what_it_found(tmp_path):
    said: list[str] = []
    await outline_of(bot(), tmp_path, progress=said.append)
    heads = [line for line in said if line.startswith("Step ")]
    assert len(STAGES) == 5 and not any("Writing" in name or "Planning" in name for name in STAGES)  # no stage plans a part
    assert heads == [step_line(k, 5, name) for k, name in enumerate(STAGES, 1)] and said[0] == "Step 1 of 5: Reading what the buyer asks for"
    assert not any(line.startswith("Written:") for line in said)
    assert said == [
        "Step 1 of 5: Reading what the buyer asks for",
        "Found 7 requirements, 3 pass/fail conditions, 2 scoring criteria and no rules on submission and layout",
        "Step 2 of 5: Finding the parts of the response", "The buyer sets out 3 parts of the response", "The response has 3 parts",
        "Part 1 of 3: 3 Technical", "Part 2 of 3: 4 Management", "Part 3 of 3: Form P Price form",
        "Step 3 of 5: Placing each requirement in a part", "Placing 11 items in 3 parts", "Placed 10 of 11 items; 1 kept out of the parts",
        "Step 4 of 5: Checking the outline and putting it right", "Found nothing to fix",
        "Step 5 of 5: Putting the outline together"]


async def test_making_an_outline_makes_no_plan_call(tmp_path):
    model = bot()
    events: list[dict] = []
    record = await outline_of(model, tmp_path, build=events.append)
    assert not any(system == PLAN for system, _ in model.asked) and not any(k.startswith("5-plan") for k in record["calls"])
    assert not any(f["step"].startswith("5-plan") for f in record["faults"]) and not any(e["kind"] == "written" for e in events)


def test_a_step_head_has_the_exact_form_the_page_groups_by():
    assert step_line(3, 6, "Placing each requirement in a part") == "Step 3 of 6: Placing each requirement in a part"
    assert re.fullmatch(r"Step \d+ of \d+: .+", step_line(12, 12, "x"))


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
    model = bot(place=lambda user, n: place_answer(user, skip=("R3",)))
    said: list[str] = []
    record = await outline_of(model, tmp_path, progress=said.append)
    assert "Placed 9 of 11 items; 1 kept out of the parts; 1 not placed" in said
    again = next(u for s, u in model.asked if s == PLACE and "FAULTS IN YOUR EARLIER ANSWER" in u)
    assert "R3: not answered" in again and "R1 |" not in again.split("ITEMS (label")[1]  # only the faulty label is asked again
    assert record["calls"]["3-place"] == 3
    assert {"step": "4-check", "fault": "first pass: not answered x1"} in record["faults"]
    r3 = next(i for i in record["items"] if i["label"] == "R3")
    assert (r3["where"], r3["places"], r3["status"]) == ("not_placed", [], "")
    assert record["totals"]["requirement"]["not_placed"] == 1
    adds_up(record)


# ---- the kept planning code (for the content-outline tool; the proposal outline does not call it)
def plan_answer(user: str) -> dict:
    """Every item answered here in full or mentioned here gets an entry."""
    shown = user.split("ITEMS ANSWERED HERE IN FULL")[1].split("THE BUYER'S HEADINGS")[0]
    labels = re.findall(r"^([RG]\d+) \|", shown, re.M)
    return {"what_it_is": "A part", "must_show": [], "items": [{"label": lab, "say": f"answer {lab}", "nothing_to_write": False} for lab in labels],
            "risks": [], "split": {"decision": "no split", "reason": "short", "at_part_level": [], "subsections": []}}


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


async def planned(tmp_path, plan):
    """The run of an outline with every part planned by the kept code: (the planner's model, the run)."""
    ledger, view = bid(tmp_path)
    run = await drafted_run(bot(), ledger, view, about="the whole response")
    model = Scripted(completions=lambda system, user: plan(user) if isinstance(plan(user), str) else json.dumps(plan(user)))
    run.asker.client = model
    await plan_parts(run, run.parts)
    return model, run


async def test_a_plan_that_loses_an_item_is_asked_again_once_and_the_second_answer_is_kept(tmp_path):
    model, run = await planned(tmp_path, lambda user: _loses_r1(user) if _is_first_ask_of_s1(user) else plan_answer(user))
    asked = _plan_asks(model)
    assert len(asked) == 2 and asked[1].startswith(asked[0]) and "YOUR EARLIER ANSWER" in asked[1]
    assert "items omitted from 'items': R1" in asked[1].split("FAULTS IN YOUR EARLIER ANSWER")[1]
    assert run.plans["S1"]["check"] == [] and [r["label"] for r in run.plans["S1"]["plan"]["items"]].count("R1") == 1
    assert [f["fault"] for f in run.asker.faults if f["step"] == "5-plan-S1"] == ["first pass: items omitted from 'items': R1"]


async def test_a_plan_that_is_still_faulty_after_the_second_ask_keeps_its_faults(tmp_path):
    model, run = await planned(tmp_path, lambda user: _loses_r1(user) if user.split("\n")[1].startswith("S1 | ") else plan_answer(user))
    assert len(_plan_asks(model)) == 2
    assert run.plans["S1"]["check"] == ["items omitted from 'items': R1"]
    assert [f["fault"] for f in run.asker.faults if f["step"] == "5-plan-S1"] == ["first pass: items omitted from 'items': R1",
                                                                                   "items omitted from 'items': R1"]


async def test_a_plan_with_no_answer_is_asked_again_and_a_clean_plan_is_asked_once(tmp_path):
    model, run = await planned(tmp_path, lambda user: "not json" if _is_first_ask_of_s1(user) else plan_answer(user))
    assert len(_plan_asks(model)) == 2 and run.plans["S1"]["check"] == []
    clean = _plan_asks(model, "S2")
    assert len(clean) == 1 and "YOUR EARLIER ANSWER" not in clean[0]
    assert "(empty)" not in _plan_asks(model)[1] and "not json" in _plan_asks(model)[1]
    assert [f["fault"] for f in run.asker.faults if f["step"] == "5-plan-S1"][1:] == ["first pass: the call gave nothing usable"]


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


# ---- twins, evaluation statements, mentions, forms and the due date
async def test_a_requirement_that_is_also_a_pass_fail_condition_is_placed_once_shown_once_and_counted_in_both_lists(tmp_path):
    model = bot()
    record = await outline_of(model, tmp_path)
    by = {i["label"]: i for i in record["items"]}
    assert (by["R2"]["same_as"], by["G1"]["same_as"], by["R1"]["same_as"]) == ("G1", "R2", "")
    assert {k: by["R2"][k] for k in ("places", "main", "status", "where")} == {k: by["G1"][k] for k in ("places", "main", "status", "where")}
    assert not any("R2" in p["items"] + p["also"] for p in record["parts"])
    first = [u for s, u in model.asked if s == PLACE][0]
    assert not re.search(r"^R2 \|", first, re.M) and "G1 | gate, also requirement R2 | " in first
    assert record["totals"]["requirement"]["in_parts"] == 6 and record["totals"]["gate"]["in_parts"] == 3
    assert "- G1 (pass/fail; also R2) (Bidders must hold ISO 27001): main S1" in record["markdown"]
    assert not re.search(r"^- R2", record["markdown"], re.M)


async def test_evaluation_statements_are_placed_in_a_batch_of_their_own_with_no_main_place(tmp_path):
    def place(user, n):
        ans = place_answer(user)
        if "C1 | criterion" in user and "FAULTS" not in user:  # the batch of evaluation statements: a main place is a fault
            ans["placements"][0]["main"] = "S1"
        return ans

    model = bot(place=place)
    record = await outline_of(model, tmp_path)
    asked = [u.split("ITEMS (label")[1] for s, u in model.asked if s == PLACE]
    labels = [re.findall(r"^([RGC]\d+) \|", a, re.M) for a in asked]
    assert sorted(labels) == [["C1"], ["C1", "C2"], ["R1", "R3", "R4", "R5", "R6", "R7", "G1", "G2", "G3"]]
    assert "C1: an evaluation statement has no main place: leave main out" in next(a for a in asked if "FAULTS" in a)
    assert {"step": "4-check", "fault": "first pass: an evaluation statement has no main place: leave main out x1"} in record["faults"]
    c1 = next(i for i in record["items"] if i["label"] == "C1")
    assert (c1["places"], c1["main"], c1["where"]) == (["S1"], "", "in_parts") and record["parts"][0]["criteria"] == ["C1", "C2"]


async def test_a_richer_outline_has_a_form_with_what_it_is_for_and_its_rows_a_mention_a_whole_response_statement_and_the_teams_date(tmp_path):
    model = rich_bot()
    ledger, _, record = await rich_outline(model, tmp_path)
    s1, s2, s3 = record["parts"]
    assert (s3["kind"], s3["purpose"], s3["tables"]) == ("form", FORM_PURPOSE, ["T1"])
    assert (s1["items"][0], s1["criteria"], s2["also"], s2["items"]) == ("R1", ["C1"], ["R1"], [])
    assert next(i for i in record["items"] if i["label"] == "C2")["where"] == "whole"
    placing = [u for s, u in model.asked if s == PLACE][0]
    assert ("S3 | Form P Price form | form | limit: none | for: " + FORM_PURPOSE + " | the buyer's words: Form P Price form Complete Form P with a price for every line item of the service.\n"
            "  rows of its form (T1, 3 rows):\n    Item | Unit price | Quantity\n") in placing
    assert record["due"] == {"value": TEAM_DUE, "source": "team", "doc": "", "fact_id": "", "set_on": ledger.log()[-1]["at"][:10]}
    md = record["markdown"]
    assert f"Due: {TEAM_DUE} (set by the team on {record['due']['set_on']})" in md and "What it is for: " + FORM_PURPOSE + "." in md
    assert "Also mentioned here (answered in full elsewhere):\n- R1 (answered in full at S1 3 Technical)" in md
    assert "Must show" not in md and "Answered here:" in md
    assert "## Scored across the whole response\n- C2 (The whole response is scored for clarity and brevity (10 points))" in md


def test_each_item_is_shown_with_its_twin():
    info = items_info(small())
    assert info["R1"] == {"heading": "3. Requirements", "text": "The system must report positions every 30 seconds", "kind": "requirement",
                          "hint": "Technical; the whole proposal", "twin": ""}


async def test_an_instruction_stored_as_guidance_is_not_applied_when_the_outline_is_made_again_and_is_kept(tmp_path):
    given = [{"id": "I1", "source": "words", "words": "lead with the price", "at": "", "state": "applied", "reason": "", "did": [],
              "guidance": ["whole"], "guided": ["the whole response"], "withdrawn_at": ""}]
    model = bot()
    ledger, view = bid(tmp_path)
    record = await make_outline(model, ledger, view, about="the whole response", instructions=given)
    (i1,) = record["instructions"]
    assert (i1["id"], i1["words"], i1["state"], i1["reason"]) == ("I1", "lead with the price", "not applied", "this belongs to the content outline")
    assert not any(k in p for p in record["parts"] for k in ("guidance", "plan", "plan_faults"))
    assert all("I1" not in u for s, u in model.asked if s == REPAIR) and "set_guidance" not in REPAIR
    assert "- I1: \"lead with the price\": not applied: this belongs to the content outline" in record["markdown"]
    assert given[0]["state"] == "applied" and record["instructions"] is not given


async def test_an_instruction_that_changed_the_outline_is_applied_again_even_when_it_also_guided(tmp_path):
    given = [{"id": "I1", "source": "words", "words": "put R1 in the management part and lead it with the price", "at": "", "state": "applied",
              "reason": "", "did": ["Moved R1"], "guidance": ["S2"], "guided": ["S2 (4 Management)"], "withdrawn_at": ""}]
    model = bot(repair=lambda user, n: {"calls": [{"tool": "done", "finding": "I1", "reason": "it already holds"}] if "I1 | I |" in user else {"calls": []}})
    ledger, view = bid(tmp_path)
    record = await make_outline(model, ledger, view, about="the whole response", instructions=given)
    assert record["instructions"][0]["state"] == "applied" and any("I1 | I |" in u for s, u in model.asked if s == REPAIR)


# ---- how long each model call took
class _Client:
    """A client whose n-th ask gives the n-th reply (an Exception is raised); no model."""

    def __init__(self, *replies):
        self.replies = list(replies)

    async def ask(self, system, user, purpose, *, effort, max_tokens):
        out = self.replies.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


async def test_each_call_keeps_its_full_step_name_in_order_and_a_failed_call_is_kept_with_ok_false(monkeypatch):
    clock = iter([10.0, 12.34, 20.0, 25.0, 25.0, 25.0])  # the Asker began at 5; call 1 ran 10 to 12.34, call 2 (it fails) 20 to 25
    monkeypatch.setattr("fact_extractor.outline.asking.time", SimpleNamespace(monotonic=lambda: next(clock)))
    asker = Asker(_Client('{"a": 1}', RuntimeError("down"), "{}"), began=5.0)
    await asker.call("1b-find", "s", "u", purpose="p")
    await asker.call("1b-find-again", "s", "u", purpose="p")
    await asker.call("3-place-again-batch1", "s", "u", purpose="p")
    assert [t["step"] for t in asker.timings] == ["1b-find", "1b-find-again", "3-place-again-batch1"]
    assert [t["ok"] for t in asker.timings] == [True, False, True]
    assert asker.timings[0] == {"step": "1b-find", "started": 5.0, "seconds": 2.3, "ok": True}
    assert asker.timings[1]["started"] == 15.0 and asker.timings[1]["seconds"] == 5.0
    assert list(asker.calls) == ["1b-find", "3-place"] and asker.calls["1b-find"] == 2


async def test_a_call_refused_for_an_internal_fact_records_no_timing():
    asker = Asker(_Client("{}"), internal_texts=["secret note"])
    with pytest.raises(OutlineError):
        await asker.call("2-structure", "s", "has secret note in it", purpose="p")
    assert asker.timings == []


async def test_the_record_has_one_timing_per_call_with_numbers_not_below_zero(tmp_path):
    model = bot(structure=lambda user, n: {**structure_answer(user), "source": "nobody"} if n == 1 else structure_answer(user))
    record = await outline_of(model, tmp_path)
    steps = [t["step"] for t in record["timings"]]
    assert len(steps) == sum(record["calls"].values()) and "2-structure" in steps and "2-structure-again" in steps
    assert steps.index("2-structure") < steps.index("2-structure-again")
    assert all(isinstance(t["seconds"], float) and t["seconds"] >= 0 and t["started"] >= 0 and t["ok"] is True for t in record["timings"])
    assert all(list(t) == ["step", "started", "seconds", "ok"] for t in record["timings"])
