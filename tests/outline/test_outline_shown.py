"""A stored outline as its readers show it: the counts, the answers, a part's plan in any shape, and the whole outline as the page shows
it, from a record of version 1, of version 2 made before instructions, and of one with instructions. No model is called."""

from __future__ import annotations

import copy

from runkit import carrying_out, plain_bot, plain_outline, rich_bot, rich_outline

from fact_extractor.domain.records import Rec
from fact_extractor.outline import counts_of, edit_outline, page_record, plan_shown
from fact_extractor.outline.shown import answers_of

PAGE_FIELDS = ["id", "about", "created", "version", "editable", "answerable", "due", "parts", "groups", "whole", "whole_criteria", "sending",
               "left_out", "no_response", "not_criteria", "not_placed", "questions", "answers", "conflicts", "instructions", "counts", "owners", "planning"]
PART_FIELDS = ["key", "title", "kind", "proposed", "limit", "group", "purpose", "buyer_words", "returned_as", "tables", "items", "also", "criteria",
               "plan", "plan_faults", "guidance", "owner", "reviewer", "budget", "due", "status", "owner_is_reviewer"]
LINK = {"conflict_id": "k_1", "title": "Two reporting intervals", "internal": False, "labels": ["R1"], "parts": ["S1", "S2"]}
GUIDE = "in the management part, lead with the monthly report"


def item_view(label: str, **over: object) -> Rec:
    return {"label": label, "list": "requirement", "text": "", "same_as": "", "main": "", "places": [], "status": "", "reason": "", "heading": "", "say": "",
            "nothing_to_write": False, "conflicts": [], "fact_ids": [], **over}


def test_the_counts_take_a_twin_once_and_leave_out_the_statements():
    record = {"items": [{"label": "R1", "list": "requirement", "where": "in_parts"}, {"label": "R2", "list": "requirement", "same_as": "G1", "where": "in_parts"},
                        {"label": "G1", "list": "gate", "same_as": "R2", "where": "sending"}, {"label": "R3", "list": "requirement", "where": "left_out"},
                        {"label": "C1", "list": "criterion", "where": "whole"}, {"label": "R4", "list": "requirement", "where": "not_placed"}]}
    assert counts_of(record) == {"items": 4, "left_out": 1, "sending": 1, "not_placed": 1, "whole": 0}
    assert counts_of({}) == {"items": 0, "left_out": 0, "sending": 0, "not_placed": 0, "whole": 0}


def test_the_answers_are_those_given_then_those_that_closed_a_question_with_no_change():
    record = {"answers": [{"question": "Q1?", "answer": "Merge them"}, {"question": "Q2?", "answer": "No", "changed": False}],
              "questions": [{"finding": "M1-a", "question": "Q3?"}, {"finding": "M1-b", "question": "Q4?"}]}
    assert answers_of(record, {"M1-b": {"option": "2", "answer": "Keep it"}}) == [
        {"question": "Q1?", "answer": "Merge them", "changed": True}, {"question": "Q2?", "answer": "No", "changed": False},
        {"question": "Q4?", "answer": "Keep it", "changed": False}]


def test_a_plan_is_shown_in_one_shape_whatever_it_was_stored_as():
    assert plan_shown(None) is None and plan_shown("text") is None
    assert plan_shown({}) == {"what_it_is": "", "must_show": [], "risks": [],
                              "split": {"decision": "", "reason": "", "at_part_level": [], "subsections": []}}
    plan = {"what_it_is": "The answer", "must_show": [{"text": "It works", "labels": ["R1", 3]}, "loose", {"headline": "Show it works", "text": "It works again", "labels": []}], "risks": ["late", 7],
            "split": {"decision": "split", "reason": "two topics", "at_part_level": ["C1"],
                      "subsections": [{"title": "A", "proposed": True, "labels": ["R1"]}, {"title": "B"}]}}
    assert plan_shown(plan) == {"what_it_is": "The answer", "must_show": [{"headline": "", "text": "It works", "labels": ["R1"]},
                                                         {"headline": "Show it works", "text": "It works again", "labels": []}], "risks": ["late"],
                                "split": {"decision": "split", "reason": "two topics", "at_part_level": ["C1"],
                                          "subsections": [{"title": "A", "proposed": True, "labels": ["R1"]},
                                                          {"title": "B", "proposed": False, "labels": []}]}}


async def test_the_page_shows_every_part_with_its_items_and_mentions_and_every_list_and_no_plan(tmp_path):
    _, _, record = await rich_outline(rich_bot(), tmp_path)
    page = page_record(record, closed={}, links=[LINK])
    assert list(page) == PAGE_FIELDS and (page["id"], page["version"], page["editable"], page["answerable"]) == ("o_0123456789", 3, "", True)
    assert page["due"] == {"value": "10 March 2027 at noon", "source": "team", "doc": "", "set_on": page["due"]["set_on"]}
    s1, s2, s3 = page["parts"]
    assert list(s1) == PART_FIELDS and (s1["key"], s1["title"], s1["guidance"], s1["plan_faults"]) == ("S1", "3 Technical", [], [])
    r1_facts = next(x["fact_ids"] for x in record["items"] if x["label"] == "R1")
    assert r1_facts and s1["items"][0] == item_view("R1", text="Report positions", main="S1", places=["S1", "S2"], conflicts=["k_1"],
                                                    fact_ids=r1_facts)
    assert [x["label"] for x in s1["items"]] == ["R1", "R3", "R4", "R6", "R7", "G1", "G2", "G3"] and [x["label"] for x in s1["criteria"]] == ["C1"]
    assert s2["also"] == [item_view("R1", text="Report positions", main="S1", places=["S1", "S2"], conflicts=["k_1"],
                                    fact_ids=r1_facts)]
    assert s1["plan"] is None and all(p["plan"] is None and p["plan_faults"] == [] and p["guidance"] == [] for p in page["parts"])
    assert (s3["kind"], s3["tables"], s3["purpose"][:6]) == ("form", ["T1"], "Prices")
    assert [x["label"] for x in page["whole_criteria"]] == ["C2"] and page["whole"] == []
    assert [x["label"] for x in page["left_out"]] == ["R5"] and page["sending"] == page["no_response"] == page["not_placed"] == []
    assert page["questions"][0]["question"].startswith("Should the management part") and page["answers"] == [] and page["instructions"] == []
    assert page["conflicts"] == [{"id": "k_1", "title": "Two reporting intervals", "internal": False, "labels": ["R1"], "parts": ["S1", "S2"]}]
    assert page["counts"] == counts_of(record) and page["groups"] == []


async def test_the_page_shows_the_customers_instructions_and_a_writing_instruction_is_not_applied(tmp_path):
    ledger, view, record = await plain_outline(tmp_path)
    move = [[{"tool": "move_items", "labels": ["R3"], "from": "S1", "to": "S3"}], [{"tool": "done"}]]
    got = await edit_outline(plain_bot(repair=carrying_out(move)), ledger, view, record=record, words="answer R3 in the price form")
    page = page_record({"id": "o_aaaaaaaaaa", **got.record}, closed={}, links=[])
    assert [p["guidance"] for p in page["parts"]] == [[], [], []]
    (shown,) = page["instructions"]
    assert {k: shown[k] for k in ("id", "words", "source", "state", "reason", "guidance")} == {
        "id": "I1", "words": "answer R3 in the price form", "source": "words", "state": "applied", "reason": "", "guidance": []}
    assert shown["did"] and "plan" not in str(got.record["parts"])


async def test_a_version_2_record_with_a_plan_loads_and_shows_no_plan_and_is_shown_as_version_3(tmp_path):
    _, _, record = await plain_outline(tmp_path)
    plan = {"what_it_is": "The technical answer", "must_show": [{"text": "It works", "labels": ["R1"]}], "risks": ["late"],
            "items": [{"label": "R1", "say": "Say it works", "nothing_to_write": True}],
            "split": {"decision": "split", "reason": "two topics", "at_part_level": [], "subsections": [{"title": "A", "proposed": True, "labels": ["R1"]}]}}
    old = {**record, "version": 2, "parts": [{**p, "plan": plan, "plan_faults": ["lost in split"], "guidance": ["I1"]} for p in record["parts"]],
           "instructions": [{"id": "I1", "source": "words", "words": GUIDE, "at": "", "state": "applied", "reason": "", "did": [], "guidance": ["S2"],
                             "withdrawn_at": ""}]}
    page = page_record(old, closed={}, links=[])
    assert page["version"] == 3 and page["answerable"] is True and page["editable"] == ""
    assert all(p["plan"] is None and p["plan_faults"] == [] and p["guidance"] == [] for p in page["parts"])
    assert all(x["say"] == "" and x["nothing_to_write"] is False for p in page["parts"] for x in p["items"])
    assert page["instructions"][0]["words"] == GUIDE and page["instructions"][0]["guidance"] == []  # kept, but it guides no part's plan


async def test_the_page_reads_a_version_1_record_and_one_made_before_instructions_with_defaults(tmp_path):
    _, _, record = await plain_outline(tmp_path)
    before = {k: v for k, v in record.items() if k != "instructions"}
    page = page_record(before, closed={}, links=[])
    assert page["instructions"] == [] and [p["guidance"] for p in page["parts"]] == [[], [], []] and page["editable"] == ""
    old = copy.deepcopy(before)
    del old["version"]
    old["parts"] = [{"key": "S1", "title": "Technical", "kind": "section", "items": ["R1"], "plan": "not a plan"}]
    old["items"] = [{"label": "R1", "list": "requirement", "text": "Report positions", "places": ["S1"], "where": "in_parts"}]
    old["due"] = None
    page = page_record(old, closed={}, links=[])
    assert (page["version"], page["due"], page["answerable"]) == (3, None, False)  # a version-1 record is shown as the current version
    assert page["editable"] == "outline o_0123456789 was made before it could be changed in words: make the outline again"
    (s1,) = page["parts"]
    assert (s1["also"], s1["criteria"], s1["purpose"], s1["plan"], s1["returned_as"], s1["guidance"]) == ([], [], "", None, [], [])
    assert s1["items"] == [item_view("R1", text="Report positions", places=["S1"])]


def test_an_item_carries_its_facts_in_the_records_order_and_a_label_the_record_does_not_list_carries_none():
    record = {"parts": [{"key": "S1", "title": "Technical", "kind": "section", "items": ["R1", "R9"]}],
              "items": [{"label": "R1", "list": "requirement", "text": "Report positions", "fact_ids": ["f_b", "f_a"], "places": ["S1"],
                         "where": "in_parts"}]}
    r1, r9 = page_record(record, closed={}, links=[])["parts"][0]["items"]
    assert (r1["fact_ids"], r9["fact_ids"], r9["list"]) == (["f_b", "f_a"], [], "")
