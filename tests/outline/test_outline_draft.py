"""The draft: its reading helpers, the check of buyer's words, and the invariants that stop a run when a tool breaks the outline."""

from __future__ import annotations

import copy

import pytest
from draftkit import PRICE_SHEET, UNIT_TEXT, draft, placed, with_criterion

from fact_extractor.outline import OutlineError
from fact_extractor.outline.draft import Refuse, cell, fid, norm_words, not_in_documents, part_tables, swap_place
from fact_extractor.outline.gather import one_line
from fact_extractor.outline.shaping import labels_of


def test_the_draft_keeps_its_own_copy_of_what_it_was_given():
    parts = [{"key": "S1", "title": "A", "kind": "section", "proposed": False, "from": ["P1"]}]
    placements = {"R1": placed("S1")}
    d = draft(parts=parts, placements=placements, returned_as=[], items_info={"R1": {"heading": "", "text": "", "kind": "requirement"}})
    d.parts[0]["title"] = "changed"
    d.placements["R1"]["places"].append("S9")
    assert parts[0]["title"] == "A" and placements["R1"]["places"] == ["S1"]


def test_reading_the_parts_and_their_names():
    d = draft()
    assert d.keys() == ["S1", "S2", "S3", "S4"] and d.part("S3")["title"] == "Pricing" and d.part("S9") is None
    assert d.name("S2") == "S2 (Extras)" and d.name("S9") == "S9"
    assert d.targets() == ["S1", "S2", "S3", "S4", "whole"]
    assert d.returned_names("S3") == [PRICE_SHEET] and d.returned_names("S1") == []
    assert d.at("S4") == ["R6"] and d.at("S2") == [] and d.at("S1") == ["R1", "R2", "R3", "R4", "R5", "R6"]
    assert d.main("R6") == "S1" and d.places("R6") == ["S1", "S4"] and not d.is_criterion("R6")


def test_groups_make_classes_of_parts_and_the_targets_list_them():
    d = draft(groups=[{"key": "V1", "title": "Volume 1", "parts": ["S3", "S4"]}])
    assert d.group_of("S3")["key"] == "V1" and d.group_of("S1") is None and d.group_key_of("S4") == "V1"
    assert [p["key"] for p in d.seq_of("S3")] == ["S3", "S4"] and [p["key"] for p in d.seq_of("S1")] == ["S1", "S2"]
    assert d.targets() == ["S1", "S2", "S3", "S4", "V1", "whole"]


def test_where_an_item_sits_in_words_its_main_place_first():
    d = draft(groups=[{"key": "V1", "title": "Volume 1", "parts": ["S3", "S4"]}])
    d.placements["R1"] = placed("S1", "V1", "S4", "S99", main="S4")
    d.placements["R2"] = {"places": [], "main": "", "status": "left out", "reason": "x"}
    d.placements["R3"] = {"places": [], "main": "", "status": "", "reason": ""}
    assert d.where_text("R1") == "main S4 Certification form; also S1 Technical response, group V1 Volume 1, S99"
    assert d.where_text("R4") == "main S1 Technical response" and d.where_text("R6") == "main S1 Technical response; also S4 Certification form"
    assert d.where_text("R2") == "left out" and d.where_text("R3") == "no place" and d.where_text("R404") == "not placed"
    assert with_criterion().where_text("C1") == "S1 Technical response; S3 Pricing"  # an evaluation statement has no main place


def test_the_snapshot_is_a_copy_in_a_fixed_shape():
    d = draft()
    s = d.snapshot()
    assert list(s) == ["parts", "returned_as", "not_parts", "groups", "placements"]
    assert s["placements"]["R6"] == {"places": ["S1", "S4"], "main": "S1", "status": "", "reason": ""}
    d.parts[0]["title"] = "changed"
    assert s["parts"][0]["title"] == "Technical response"


def test_a_trial_is_a_copy_whose_changes_leave_the_draft_as_it_is():
    d = with_criterion()
    d.questions.append({"finding": "K1-x", "options": []})
    before, findings, questions = d.snapshot(), copy.deepcopy(d.findings), copy.deepcopy(d.questions)
    t = d.trial()
    t.parts[0]["title"] = "changed"
    t.parts.pop()
    t.groups.append({"key": "V1", "title": "v", "parts": []})
    t.returned_as.clear()
    t.not_parts.append({"label": "P9"})
    t.placements["R6"]["places"].remove("S4")
    t.placements["R1"]["main"] = "S2"
    next(iter(t.findings.values()))["state"] = "left"
    t.questions[0]["finding"] = "other"
    t.moved.add("R1")
    t.gone["S4"] = "S1"
    t.changes.append({"tool": "x"})
    t.refusals.append({"message": "x"})
    t.named_in["K1-x"] = [1]
    assert d.snapshot() == before and d.findings == findings and d.questions == questions
    assert (d.moved, d.gone, d.changes, d.refusals, d.named_in) == (set(), {}, [], [], {})
    assert t.items_info is d.items_info and t.headings is d.headings and t.units_by_doc is d.units_by_doc
    assert t.unit_words is d.unit_words and t.heading_of is d.heading_of


def test_the_rows_of_a_parts_form_come_from_the_tables_it_is_sent_back_as_followed_through_merged_parts():
    attachments = [{"ref": "T1", "decision": "send back", "part": "S4"}, {"ref": "T2", "decision": "read only", "part": "S4"},
                   {"ref": "H3", "decision": "send back", "part": "S4"}, {"ref": "T3", "decision": "send back", "part": "S7"},
                   {"ref": "T4", "decision": "send back", "part": ""}, {"ref": "T5", "decision": "send back", "part": "S9"}, "junk"]
    gone = {"S7": "S8", "S8": "S3", "S9": "S9x"}
    assert part_tables(attachments, gone, ["S1", "S3", "S4"]) == {"S4": ["T1"], "S3": ["T3"]}
    tables = [{"ref": "T1", "all_rows": ["Item | Yes/No", "Support | Yes/No"]}]
    d = draft(attachments=attachments[:2], tables=tables)
    assert d.rows()["S4"].refs == ("T1",) and d.rows()["S4"].rows == ("Item | Yes/No", "Support | Yes/No") and "S1" not in d.rows()


def test_quotes_are_found_whole_in_one_unit_whatever_the_case_quotes_dashes_and_bars():
    d = draft()
    assert d.find_quote("Pricing is set out in Section 4") == (True, "d1:u2")
    assert d.find_quote('PRICING is set out in Section 4 and the price "sheet" - Tab 2 - must be completed') == (True, "d1:u2")
    assert d.find_quote("Title: Cover Letter / Required content") == (True, "d1:u3")  # the row's "|" is shown to the model as "/"
    assert d.find_quote("answer the scope") == (True, "S1")  # the part's buyer's words, as the parts list shows them


def test_a_quote_is_refused_when_it_is_missing_short_not_there_or_spread_over_two_units():
    d = draft()
    assert d.find_quote("  ") == (False, "buyer_words is missing: copy the buyer's exact words from one line of the buyer's documents")
    assert d.find_quote(None)[0] is False
    assert d.find_quote("Section 4") == (False, not_in_documents("Section 4", short=True))
    assert d.find_quote("the supplier must also deliver tea") == (False, not_in_documents("the supplier must also deliver tea"))
    assert d.find_quote("hello Pricing is set out")[0] is False and d.find_quote(UNIT_TEXT + " hello")[0] is False


def test_helpers_write_text_the_way_the_model_is_shown_it():
    assert norm_words("A’b “C” – d|e\n  f") == "a'b \"c\" - d/e f"
    assert one_line("  a \n b  ") == "a b" and one_line("abcdef", 3) == "abc" and cell("a | b\nc") == "a / b c"
    assert not_in_documents("x" * 100) == (f'buyer_words "{"x" * 60}…" is not in the buyer\'s documents: copy the words exactly from one line '
                                           "of a buyer document, one heading, or the buyer's words shown for one part")
    assert labels_of(["a", 1, "b"]) == ["a", "b"] and labels_of("a") == []
    assert swap_place(["S1", "S2", "S3"], "S2", "S1") == ["S1", "S3"] and swap_place(["S1"], "S9", "S2") == ["S1"]
    assert fid("K1", ["S2"]) == fid("K1", ["S2"]) and fid("K3", ["S1", "4"]) == fid("K3", ["4", "S1"]) and fid("K1", ["S2"]) != fid("K2", ["S2"])
    assert issubclass(Refuse, Exception)


def test_the_invariants_hold_on_a_good_draft_and_are_counted():
    d = draft()
    d.check_invariants()
    assert d.invariants_checked == 1


@pytest.mark.parametrize("break_it, message", [
    (lambda d: d.parts.append(copy.deepcopy(d.parts[0])), "a part key repeats: ['S1', 'S2', 'S3', 'S4', 'S1']"),
    (lambda d: d.placements["R1"]["places"].append("S77"), "R1 is placed at S77, which is not a part, group or whole"),
    (lambda d: d.parts[0]["from"].append("P2"), "P2 is answered 2 times, not once"),
    (lambda d: d.parts[0].update({"from": []}), "P1 is answered 0 times, not once"),
    (lambda d: d.not_parts.append({"label": "P9", "reason": "x"}), "labels answered that were never given: {'P9'}"),
    (lambda d: d.groups.append({"key": "V1", "title": "v", "parts": ["S9"]}), "group V1 names S9, which is not a part"),
    (lambda d: d.placements["R6"].update({"main": "S3"}), "R6 has the main place 'S3', which is not one of its places ['S1', 'S4']"),
    (lambda d: d.placements["R6"].update({"main": ""}), "R6 has the main place '', which is not one of its places ['S1', 'S4']"),
    (lambda d: d.placements["R1"].pop("main"), "R1 has the main place '', which is not one of its places ['S1']"),
])
def test_a_broken_outline_stops_the_run_with_the_old_assert_message(break_it, message):
    d = draft()
    break_it(d)
    with pytest.raises(OutlineError) as e:
        d.check_invariants()
    assert str(e.value) == message


def test_an_evaluation_statement_with_a_main_place_stops_the_run_and_one_with_none_is_whole():
    d = with_criterion()
    d.check_invariants()
    d.placements["C1"]["main"] = "S1"
    with pytest.raises(OutlineError) as e:
        d.check_invariants()
    assert str(e.value) == "C1 is an evaluation statement with a main place"


def test_an_item_with_no_place_needs_no_main_place():
    d = draft()
    d.placements["R2"] = {"places": [], "main": "", "status": "sending", "reason": "x"}
    d.check_invariants()


def test_need_names_a_part_that_must_be_there():
    d = draft()
    assert d.need("S1")["key"] == "S1"
    with pytest.raises(OutlineError, match="no part S9"):
        d.need("S9")


def test_a_customer_finding_is_one_marked_so():
    d = draft(instructions=[{"id": "I1", "state": "applied", "did": ["Moved R1"]}])
    d.findings = {"I1": {"id": "I1", "check": "I", "state": "open", "customer": True}, "K1-x": {"id": "K1-x", "state": "open"}}
    assert d.is_customer("I1") and not d.is_customer("K1-x") and not d.is_customer("nope") and draft().instructions == []
