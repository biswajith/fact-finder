"""The outline as text: what each section says, from a run built by hand and from a whole run."""

from __future__ import annotations

from dataclasses import replace

import pytest
from runkit import bot, outline_of
from stepkit import small

from fact_extractor.llm.scripted import Scripted
from fact_extractor.outline.asking import Asker
from fact_extractor.outline.render import render_outline
from fact_extractor.outline.state import Run


def a_run() -> Run:
    """The small made-up bid with two parts (S1 plain, S2 a form returned as a file) and everything placed: G1 is answered in full
    in S1 and mentioned in S2, C1 scores S1 and C2 the whole response."""
    g = small()
    run = Run("the whole response", g, Asker(Scripted()))
    run.found = {"prescribed": "yes", "why": "the buyer lists them"}
    run.structure = {"source": "buyer", "why": "the buyer prescribes the parts", "returned_as": [{"name": "Prices.xlsx", "parts": ["S2"], "why": "it says so"}],
                     "attachments": [{"ref": "T1", "what": "Scores", "decision": "read only", "reason": "context"}]}
    run.parts = [{"key": "S1", "title": "Technical", "kind": "section", "proposed": False, "from": ["P1"], "limit": "10 pages", "cite": ["H1"]},
                 {"key": "S2", "title": "Price form", "kind": "form", "proposed": True, "from": [], "limit": "", "cite": [],
                  "purpose": "the prices of every line item"}]
    run.returned = {"S2": [{"name": "Prices.xlsx", "purpose": "the prices"}]}
    run.placed = {"R1": {"places": ["S1"], "main": "S1", "status": "", "reason": ""}, "R2": {"places": [], "main": "", "status": "left out", "reason": "packaging"},
                  "G1": {"places": ["S1", "S2"], "main": "S1", "status": "", "reason": ""}, "C1": {"places": ["S1"], "main": "", "status": "", "reason": ""},
                  "C2": {"places": ["whole"], "main": "", "status": "", "reason": ""}}
    run.part_items = {"S1": [g.by_label["R1"], g.by_label["G1"]], "S2": []}
    run.also_items = {"S1": [], "S2": [g.by_label["G1"]]}
    run.part_criteria = {"S1": [g.by_label["C1"]], "S2": []}
    run.whole_criteria = [g.by_label["C2"]]
    run.where = {"R1": "in_parts", "R2": "left_out", "G1": "in_parts", "C1": "in_parts", "C2": "whole"}
    run.totals = {"requirement": {"total": 2, "in_parts": 1, "group": 0, "whole": 0, "left_out": 1, "no_response": 0, "sending": 0, "not_criteria": 0, "not_placed": 0},
                  "criterion": {"total": 2, "in_parts": 1, "group": 0, "whole": 1, "left_out": 0, "no_response": 0, "sending": 0, "not_criteria": 0, "not_placed": 0},
                  "gate": {"total": 1, "in_parts": 1, "group": 0, "whole": 0, "left_out": 0, "no_response": 0, "sending": 0, "not_criteria": 0, "not_placed": 0}}
    run.plans = {"S1": {"plan": {"what_it_is": "The technical answer", "must_show": [{"text": "It works", "labels": ["R1", "C1"]}],
                                 "items": [{"label": "R1", "say": "Say it works"}, {"label": "G1", "say": "no", "nothing_to_write": True}],
                                 "risks": ["Late"], "split": {"decision": "no split", "reason": "short"}}, "check": ["a fault"]},
                 "S2": {"plan": None, "check": ["the call gave nothing usable"]}}
    return run


QUESTION = {"question": "Which part holds the form?", "finding": "M2-b", "found": "Two parts name the price form.",
            "buyer_words": [{"words": "Return Form P", "found_in": "d1:p2.1"}, {"words": "Prices go in the technical part", "found_in": "d1:p3.4"}],
            "why_open": "Each line names a different place.",
            "options": [{"key": "1", "text": "Answer prices in the form", "change": {"tool": "merge_parts", "keep": "S2", "drop": "S1"},
                         "did": "Merged S1 into S2"}, {"key": "2", "text": "Keep both parts", "change": None, "did": ""}]}
WHOLE_TOO = ' Also scored across the whole response: see "Scored across the whole response".'



def test_the_head_says_what_the_buyer_prescribes_and_counts_each_list():
    md = render_outline(a_run()).splitlines()
    assert md[:6] == ["# Outline for the whole response", "", "Buyer prescribes the outline: yes. the buyer lists them", "",
                      "Structure source: buyer. the buyer prescribes the parts", ""]
    assert "- Requirements: 2 in all; 1 placed in parts, 0 at a group of parts, 0 whole response, 1 left out, 0 packaging and sending, 0 need no response, " \
           "0 not scoring criteria, 0 not placed" in md
    assert any(line.startswith("- Scoring criteria: 2 in all; 1 placed in parts") for line in md)


def test_a_part_shows_where_it_comes_from_what_it_must_show_and_the_plan_checks_that_failed():
    md = render_outline(a_run())
    assert f"### S1 Technical (section)\nLimit: 10 pages. Scored under: C1 (Technical approach (60 points)).{WHOLE_TOO}\n" \
           "Comes from: H1 3. Requirements (d1 p2).\nFrom the buyer's item P1." in md
    assert "Must show:\n- It works [R1 (The system must report positions every 30 seconds), C1]" in md  # C1 was already written with its text
    assert "- G1: Nothing to write: no" in md and "Risks:\n- Late" in md and "No split. short" in md
    assert "Checks failed: a fault" in md
    assert f"### S2 Price form (form, proposed)\nLimit: none. Scored under: none.{WHOLE_TOO}\nWhat it is for: the prices of every line item.\n" \
           "Comes from: nothing cited.\nAdded (proposed).\nReturned as: Prices.xlsx.\nNo plan (the call gave nothing usable)." in md


def test_an_item_only_mentioned_in_a_part_is_listed_apart_with_where_it_is_answered_in_full():
    run = a_run()
    run.plans["S2"] = {"plan": {"what_it_is": "The price form", "must_show": [], "items": [{"label": "G1", "say": "Tick the certificate box"}],
                                "risks": [], "split": {"decision": "no split", "reason": "a form"}}, "check": []}
    md = render_outline(run)
    assert "Items and what to say:\n\nAlso mention (answered in full elsewhere):\n- G1: Tick the certificate box (answered in full at S1 Technical)\n" in md


def test_a_pass_fail_condition_that_is_also_a_requirement_is_written_once_and_names_its_twin():
    run = a_run()
    g = run.gathered
    twins = tuple(replace(x, twin={"G1": "R2", "R2": "G1"}.get(x.label, "")) for x in g.items)
    run.gathered = replace(g, items=twins)
    run.part_items["S1"] = [run.by_label["R1"], run.by_label["G1"]]
    run.placed.pop("R2")
    run.where["R2"] = "in_parts"
    md = render_outline(run)
    assert "## Pass/fail conditions\n- G1 (pass/fail; also R2) (Bidders must hold ISO 27001): main S1; also S2\n" in md
    assert "R2 (" not in md and "## Left out\n\n" in md


def test_forms_files_and_read_only_attachments_are_listed_as_what_to_return():
    md = render_outline(a_run())
    assert "## What to return\n- S2 Price form (form)\n- Prices.xlsx (file; answers S2) - it says so\n" in md
    assert "## Attachments only to be read\n- T1: Scores - context\n" in md


def sending_run(due: dict | None) -> Run:
    """The run of `a_run` where R2 is for sending and the bid's due date is `due`."""
    run = a_run()
    run.gathered = replace(run.gathered, due=due)
    run.placed["R2"] = {"places": [], "status": "sending", "reason": "two files, by email"}
    run.where["R2"] = "sending"
    run.totals["requirement"].update(left_out=0, sending=1)
    return run


def test_packaging_and_sending_follows_what_to_return_with_the_due_date_and_each_item_for_sending():
    md = render_outline(sending_run({"value": "2026-12-04 14:00 MT", "source": "document", "fact_id": "f_d9", "doc": "Addendum 1", "set_on": ""}))
    assert ("## Packaging and sending\nDue: 2026-12-04 14:00 MT (Addendum 1)\n\n- R2 (Data must be kept for 7 years): two files, by email\n"
            "\n## Attachments only to be read") in md
    assert md.index("## What to return") < md.index("## Packaging and sending") < md.index("## Parts")
    assert "## Left out\n\n## Needs no response" in md  # the item is no longer left out
    assert "0 left out, 1 packaging and sending, 0 need no response" in md


def test_packaging_and_sending_has_no_due_line_when_the_bid_has_no_due_date_and_leaves_out_an_empty_doc_name():
    assert "## Packaging and sending\n- R2 (Data must be kept for 7 years): two files, by email\n" in render_outline(sending_run(None))
    assert "Due: 3 March\n" in render_outline(sending_run({"value": "3 March", "source": "document", "fact_id": "f_d9", "doc": "", "set_on": ""}))
    assert "## Packaging and sending\n\n## Attachments" in render_outline(a_run())  # nothing to send and no date: the heading alone


@pytest.mark.parametrize(("due", "line"), [
    ({"value": "10 March", "source": "team", "doc": "", "fact_id": "", "set_on": "2026-11-02"}, "Due: 10 March (set by the team on 2026-11-02)"),
    ({"value": "10 March", "source": "internal", "doc": "", "fact_id": "", "set_on": ""}, "Due: 10 March (from our own records)"),
    ({"value": "17 March", "source": "document", "doc": "Addendum 1", "fact_id": "", "set_on": ""}, "Due: 17 March (Addendum 1)")],
    ids=["team", "internal", "document"])
def test_the_due_date_says_where_it_comes_from(due, line):
    assert f"## Packaging and sending\n{line}\n\n- R2 (" in render_outline(sending_run(due))


def test_items_with_no_part_are_listed_under_their_own_headings():
    md = render_outline(a_run())
    assert "## Applies to the whole response\n\n## Scored across the whole response\n- C2 (Price (40 points))\n" in md
    assert "## Left out\n- R2 (Data must be kept for 7 years): packaging" in md
    assert "## Pass/fail conditions\n- G1 (Bidders must hold ISO 27001): main S1; also S2" in md
    assert md.endswith("## Not placed (no answer)\n")


def test_what_was_checked_and_changed_shows_changes_questions_and_each_finding_that_was_left():
    run = a_run()
    run.repair = {"turns": 2, "parts_before": 3, "parts_after": 2, "before_titles": [["S1", "A"], ["S2", "B"], ["S3", "C"]],
                  "after_titles": [["S1", "A"], ["S2", "B"]], "moved_items": 4, "places_added": 3, "places_removed": 0, "items_moved": 1,
                  "refusals": [{"turn": 1}],
                  "changes": [{"did": "merged S3 into S2", "finding": "M1-a", "reason": "same form"}],
                  "questions": [QUESTION],
                  "findings": [{"id": "K1-a", "state": "fixed", "what": "fixed one"}, {"id": "K2-b", "state": "left", "what": "empty part", "reason": "it is a template"},
                               {"id": "K3-c", "state": "open", "what": "an open one"},
                               {"id": "K4-d", "state": "not settled", "what": "a stuck one", "reason": "named twice and still open"}]}
    md = render_outline(run)
    assert ("## What was checked and changed\n\nParts before (3): S1 A; S2 B; S3 C\nParts after (2): S1 A; S2 B\n\n"
            "4 findings, 1 changes, 1 refused calls, 2 turns, 4 items now placed differently (3 also placed, 0 taken out of a part, 1 moved).\n\n"
            "- merged S3 into S2 (finding M1-a: same form)\n") in md
    assert ("### Questions for you\n\n- Which part holds the form? (finding M2-b)\n  What was found: Two parts name the price form.\n"
            '  The buyer\'s words: "Return Form P" (d1:p2.1); "Prices go in the technical part" (d1:p3.4)\n'
            "  Why the documents do not settle it: Each line names a different place.\n"
            "  - 1. Answer prices in the form (changes the outline: Merged S1 into S2)\n  - 2. Keep both parts\n  - None of these\n") in md
    assert ("### Findings left as they are\n- K2-b empty part: left as it is. it is a template\n- K3-c an open one: not settled.\n"
            "- K4-d a stuck one: not settled. named twice and still open\n") in md


def test_an_answered_question_says_when_it_left_the_outline_as_it_is():
    run = a_run()
    run.repair = {"turns": 0, "parts_before": 2, "parts_after": 2, "before_titles": [], "after_titles": [], "moved_items": 0, "places_added": 0,
                  "places_removed": 0, "items_moved": 0, "refusals": [], "changes": [], "questions": [], "findings": []}
    run.answers = [{"finding": "M2-b", "question": "Which part holds the form?", "answer": "Answer prices in the form", "changed": True},
                   {"finding": "M3-c", "question": "Is the annex sent back?", "answer": "Keep both parts", "changed": False}]
    md = render_outline(run)
    assert ("### Answered questions\n\n- Which part holds the form? (finding M2-b)\n  - Answer: Answer prices in the form\n\n"
            "- Is the annex sent back? (finding M3-c)\n  - Answer: Keep both parts (the outline was left as it is)\n") in md


def test_a_run_with_nothing_left_says_none_and_a_run_without_repair_has_no_such_block():
    run = a_run()
    assert "What was checked and changed" not in render_outline(run)
    run.repair = {"turns": 0, "parts_before": 2, "parts_after": 2, "before_titles": [], "after_titles": [], "moved_items": 0, "places_added": 0,
                  "places_removed": 0, "items_moved": 0, "refusals": [], "changes": [], "questions": [], "findings": []}
    md = render_outline(run)
    assert "- No change was made." in md and "### Questions for you\n- none" in md and "### Findings left as they are\n- none" in md


async def test_a_whole_run_renders_the_same_text_it_stores(tmp_path):
    record = await outline_of(bot(), tmp_path)
    assert record["markdown"].count("\n### S") == 3 and record["markdown"].endswith("\n")
    assert "## What was checked and changed" in record["markdown"] and "Checks failed" not in record["markdown"]


INSTRUCTIONS = [
    {"id": "I1", "words": "answer R1 in the\nprice form", "state": "applied", "reason": "", "did": ["Moved 1 item(s) (R1) from S1 to S2"],
     "withdrawn_at": ""},
    {"id": "I2", "words": "lead with the go-live date", "state": "not applied", "reason": "the outline has no case studies part now",
     "did": [], "withdrawn_at": ""},
    {"id": "I4", "words": "drop the annex", "state": "withdrawn", "reason": "", "did": ["Removed S3"], "withdrawn_at": "2026-12-07T10:00:00+00:00"}]


def test_the_customers_instructions_are_listed_with_their_state_and_what_they_did_and_each_part_with_its_guidance():
    run = a_run()
    run.repair = {"turns": 1, "parts_before": 2, "parts_after": 2, "before_titles": [], "after_titles": [], "moved_items": 0, "places_added": 0,
                  "places_removed": 0, "items_moved": 0, "refusals": [], "changes": [], "questions": [],
                  "findings": [{"id": "I2", "check": "I", "state": "left", "what": "an instruction", "reason": "no"},
                               {"id": "K2-b", "check": "K2", "state": "left", "what": "empty part", "reason": "it is a template"}]}
    run.instructions = INSTRUCTIONS
    run.guidance = {"S1": [INSTRUCTIONS[1], {"id": "I5", "words": "keep it short"}]}
    md = render_outline(run)
    assert ("### Answered questions" not in md and "### Your instructions\n\n"
            '- I1: "answer R1 in the price form": applied\n  - Moved 1 item(s) (R1) from S1 to S2\n'
            '- I2: "lead with the go-live date": not applied: the outline has no case studies part now\n'
            '- I4: "drop the annex": withdrawn on 2026-12-07\n  - Removed S3\n\n'
            "### Findings left as they are\n- K2-b empty part: left as it is. it is a template\n") in md
    assert 'Your instructions for it: "lead with the go-live date" (I2); "keep it short" (I5)\n' in md.split("### S1")[1].split("### S2")[0]
    assert "Your instructions for it" not in md.split("### S2")[1]


def test_a_run_with_no_instruction_has_no_instructions_block():
    run = a_run()
    run.repair = {"turns": 0, "parts_before": 2, "parts_after": 2, "before_titles": [], "after_titles": [], "moved_items": 0, "places_added": 0,
                  "places_removed": 0, "items_moved": 0, "refusals": [], "changes": [], "questions": [], "findings": []}
    md = render_outline(run)
    assert "Your instructions" not in md and "### Questions for you\n- none\n\n### Findings left as they are" in md
