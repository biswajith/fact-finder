"""The outline as text: what each section says, from a run built by hand and from a whole run."""

from __future__ import annotations

from dataclasses import replace

from runkit import bot, outline_of
from stepkit import small

from fact_extractor.llm.scripted import Scripted
from fact_extractor.outline.asking import Asker
from fact_extractor.outline.render import render_outline
from fact_extractor.outline.state import Run


def a_run() -> Run:
    """The small made-up bid with two parts (S1 plain, S2 a form returned as a file) and everything placed."""
    g = small()
    run = Run("the whole response", g, Asker(Scripted()))
    run.found = {"prescribed": "yes", "why": "the buyer lists them"}
    run.structure = {"source": "buyer", "why": "the buyer prescribes the parts", "returned_as": [{"name": "Prices.xlsx", "parts": ["S2"], "why": "it says so"}],
                     "attachments": [{"ref": "T1", "what": "Scores", "decision": "read only", "reason": "context"}]}
    run.parts = [{"key": "S1", "title": "Technical", "kind": "section", "proposed": False, "from": ["P1"], "limit": "10 pages", "criteria": ["C1"],
                  "cite": ["H1"]},
                 {"key": "S2", "title": "Price form", "kind": "form", "proposed": True, "from": [], "limit": "", "criteria": [], "cite": []}]
    run.returned = {"S2": ["Prices.xlsx"]}
    run.placed = {"R1": {"places": ["S1"], "status": "", "reason": ""}, "R2": {"places": [], "status": "left out", "reason": "packaging"},
                  "G1": {"places": ["S1", "S2"], "status": "", "reason": ""}, "C1": {"places": ["S1"], "status": "", "reason": ""},
                  "C2": {"places": ["whole"], "status": "", "reason": ""}}
    run.part_items = {"S1": [g.by_label["R1"], g.by_label["G1"], g.by_label["C1"]], "S2": [g.by_label["G1"]]}
    run.where = {"R1": "in_parts", "R2": "left_out", "G1": "in_parts", "C1": "in_parts", "C2": "whole"}
    run.totals = {"requirement": {"total": 2, "in_parts": 1, "group": 0, "whole": 0, "left_out": 1, "no_response": 0, "sending": 0, "not_criteria": 0, "not_placed": 0},
                  "criterion": {"total": 2, "in_parts": 1, "group": 0, "whole": 1, "left_out": 0, "no_response": 0, "sending": 0, "not_criteria": 0, "not_placed": 0},
                  "gate": {"total": 1, "in_parts": 1, "group": 0, "whole": 0, "left_out": 0, "no_response": 0, "sending": 0, "not_criteria": 0, "not_placed": 0}}
    run.plans = {"S1": {"plan": {"what_it_is": "The technical answer", "must_show": [{"text": "It works", "labels": ["R1", "C1"]}],
                                 "items": [{"label": "R1", "say": "Say it works"}, {"label": "G1", "say": "no", "nothing_to_write": True}],
                                 "risks": ["Late"], "split": {"decision": "no split", "reason": "short"}}, "check": ["a fault"]},
                 "S2": {"plan": None, "check": ["the call gave nothing usable"]}}
    return run


def test_the_head_says_what_the_buyer_prescribes_and_counts_each_list():
    md = render_outline(a_run()).splitlines()
    assert md[:6] == ["# Outline for the whole response", "", "Buyer prescribes the outline: yes. the buyer lists them", "",
                      "Structure source: buyer. the buyer prescribes the parts", ""]
    assert "- Requirements: 2 in all; 1 placed in parts, 0 at a group of parts, 0 whole response, 1 left out, 0 packaging and sending, 0 need no response, " \
           "0 not scoring criteria, 0 not placed" in md
    assert any(line.startswith("- Scoring criteria: 2 in all; 1 placed in parts") for line in md)


def test_a_part_shows_where_it_comes_from_what_it_must_show_and_the_plan_checks_that_failed():
    md = render_outline(a_run())
    assert "### S1 Technical (section)\nLimit: 10 pages. Scored under: C1 (Technical approach (60 points)).\nComes from: H1 3. Requirements (d1 p2).\n" \
           "From the buyer's item P1." in md
    assert "Must show:\n- It works [R1 (The system must report positions every 30 seconds), C1]" in md  # C1 was already written with its text
    assert "- G1: Nothing to write: no" in md and "Risks:\n- Late" in md and "No split. short" in md
    assert "Checks failed: a fault" in md
    assert "### S2 Price form (form, proposed)\nLimit: none. Scored under: none.\nComes from: nothing cited.\nAdded (proposed).\n" \
           "Returned as: Prices.xlsx.\nNo plan (the call gave nothing usable)." in md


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
    md = render_outline(sending_run({"value": "2026-12-04 14:00 MT", "fact_id": "f_d9", "doc": "Addendum 1"}))
    assert ("## Packaging and sending\nDue: 2026-12-04 14:00 MT (Addendum 1)\n\n- R2 (Data must be kept for 7 years): two files, by email\n"
            "\n## Attachments only to be read") in md
    assert md.index("## What to return") < md.index("## Packaging and sending") < md.index("## Parts")
    assert "## Left out\n\n## Needs no response" in md  # the item is no longer left out
    assert "0 left out, 1 packaging and sending, 0 need no response" in md


def test_packaging_and_sending_has_no_due_line_when_the_bid_has_no_due_date_and_leaves_out_an_empty_doc_name():
    assert "## Packaging and sending\n- R2 (Data must be kept for 7 years): two files, by email\n" in render_outline(sending_run(None))
    assert "Due: 3 March\n" in render_outline(sending_run({"value": "3 March", "fact_id": "f_d9", "doc": ""}))
    assert "## Packaging and sending\n\n## Attachments" in render_outline(a_run())  # nothing to send and no date: the heading alone


def test_items_with_no_part_are_listed_under_their_own_headings():
    md = render_outline(a_run())
    assert "## Applies to the whole response\n- C2 (Price (40 points))" in md
    assert "## Left out\n- R2 (Data must be kept for 7 years): packaging" in md
    assert "## Pass/fail conditions\n- G1 (Bidders must hold ISO 27001): S1, S2" in md
    assert md.endswith("## Not placed (no answer)\n")


def test_what_was_checked_and_changed_shows_changes_questions_and_each_finding_that_was_left():
    run = a_run()
    run.repair = {"turns": 2, "parts_before": 3, "parts_after": 2, "before_titles": [["S1", "A"], ["S2", "B"], ["S3", "C"]],
                  "after_titles": [["S1", "A"], ["S2", "B"]], "moved_items": 4, "places_added": 3, "places_removed": 0, "items_moved": 1,
                  "refusals": [{"turn": 1}],
                  "changes": [{"did": "merged S3 into S2", "finding": "M1-a", "reason": "same form"}],
                  "questions": [{"question": "Which part holds the form?", "finding": "M2-b", "options": [{"label": "S1 Technical"}]}],
                  "findings": [{"id": "K1-a", "state": "fixed", "what": "fixed one"}, {"id": "K2-b", "state": "left", "what": "empty part", "reason": "it is a template"},
                               {"id": "K3-c", "state": "open", "what": "an open one"},
                               {"id": "K4-d", "state": "not settled", "what": "a stuck one", "reason": "named twice and still open"}]}
    md = render_outline(run)
    assert ("## What was checked and changed\n\nParts before (3): S1 A; S2 B; S3 C\nParts after (2): S1 A; S2 B\n\n"
            "4 findings, 1 changes, 1 refused calls, 2 turns, 4 items now placed differently (3 also placed, 0 taken out of a part, 1 moved).\n\n"
            "- merged S3 into S2 (finding M1-a: same form)\n") in md
    assert "### Questions for you\n\n- Which part holds the form? (finding M2-b)\n  - S1 Technical\n  - None of these\n" in md
    assert ("### Findings left as they are\n- K2-b empty part: left as it is. it is a template\n- K3-c an open one: not settled.\n"
            "- K4-d a stuck one: not settled. named twice and still open\n") in md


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
