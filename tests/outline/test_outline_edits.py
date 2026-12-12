"""The tools: each one applied once, and every refusal message at least once, as the repair agent sees them."""

from __future__ import annotations

import json

import pytest
from draftkit import (FORM_WORDS, HEADING, JOINED, MARKED_LINE, PRICE_SHEET, applied, ask_k3, call, ids, placed, refreshed, refused,
                      with_criterion, with_form)

from fact_extractor.outline import OutlineError
from fact_extractor.outline.draft import TOOL_FIELDS, Refuse
from fact_extractor.outline.edits import TOOLS, apply, set_guidance
from fact_extractor.outline.findings import refresh
from fact_extractor.outline.instructions import WHAT_EDIT, instruction_finding
from fact_extractor.outline.repair import message

GOOD = "Pricing is set out in Section 4"
ALL_TOOLS = ("merge_parts", "move_part", "move_items", "add_place", "remove_place", "set_returned_as", "add_part", "remove_part", "rename_part",
             "ask_customer", "done", "no_change", "read_section")


def test_every_tool_has_its_fields_and_its_function():
    assert tuple(TOOL_FIELDS) == ALL_TOOLS and set(TOOLS) == set(ALL_TOOLS)


def open_ids(d):
    return ", ".join(f["id"] for f in d.findings.values() if f["state"] == "open")


# ---- every call
def test_a_call_that_is_not_an_object_or_names_no_tool_is_refused():
    d = refreshed()
    assert refused(d, "text") == 'a call must be an object like {"tool": "no_change", "finding": "<id>", "reason": "..."}'
    assert refused(d, {"tool": "nope"}) == (f"'nope' is not a tool. The tools are: {', '.join(ALL_TOOLS)}")


def test_a_call_with_missing_extra_or_empty_fields_or_an_unknown_or_settled_finding_is_refused():
    d = refreshed()
    i = ids(d)
    shape = '{"tool": "no_change", "finding": "<id of an open finding>", "reason": "<why>"}'
    assert refused(d, {"tool": "no_change"}) == f"no_change: missing finding, reason. Send {shape}"
    assert refused(d, call("no_change", i["K1"], extra=1)) == f"no_change: extra is not a field of this tool. Send {shape}"
    assert refused(d, call("no_change", i["K1"], reason=" ")) == "no_change: reason is empty. Say in a sentence why this settles the finding"
    assert refused(d, call("no_change", "K9-zzzzzz")) == f"no_change: 'K9-zzzzzz' is not a finding id you were given. Open findings: {open_ids(d)}"
    applied(d, call("no_change", i["K2"]))
    assert refused(d, call("no_change", i["K2"])) == (
        f"no_change: finding {i['K2']} is already left, so it cannot be acted on. Open findings: {open_ids(d)}")
    assert [r["turn"] for r in d.refusals] == [1, 1, 1, 1, 1] and d.refusals[0]["call"] == {"tool": "no_change"}
    assert d.refusals[0]["message"] == f"no_change: missing finding, reason. Send {shape}"


def test_an_applied_call_is_recorded_with_the_buyers_words_it_rested_on_and_the_outline_is_checked():
    d = refreshed()
    i = ids(d)
    assert applied(d, call("no_change", i["K2"], reason="  the part is wanted "), turn=2) == f"Left {i['K2']} as it is: the part is wanted"
    assert d.changes == [{"turn": 2, "tool": "no_change", "finding": i["K2"], "reason": "the part is wanted",
                          "did": f"Left {i['K2']} as it is: the part is wanted"}] and d.invariants_checked == 1
    applied(d, call("move_items", i["K3"], labels=["R5"], to="S4", buyer_words=GOOD, **{"from": "S1"}))
    assert d.changes[-1]["buyer_words"] == GOOD and d.changes[-1]["found_in"] == "d1:u2"


def test_a_tool_that_breaks_the_outline_stops_the_run():
    d = refreshed()
    d.plabels.add("P99")  # the check now knows a label nothing answers
    with pytest.raises(OutlineError, match="P99 is answered 0 times, not once"):
        apply(d, call("no_change", ids(d)["K2"]), 1)


def test_the_turns_a_finding_was_named_in_are_kept_whether_the_call_was_applied_or_refused():
    d = refreshed()
    i = ids(d)
    refused(d, call("move_part", i["K1"], part="S2", after="S2"), turn=1)
    applied(d, call("move_part", i["K1"], part="S2", after="S4"), turn=2)
    apply(d, {"tool": "read_section", "heading": "H1"}, 2)
    assert d.named_in == {i["K1"]: [1, 2]}


# ---- move_part
def test_move_part_moves_a_part_and_refuses_what_changes_nothing_or_crosses_a_group():
    d = refreshed()
    k1 = ids(d)["K1"]
    assert refused(d, call("move_part", k1, part="S2", after="S2")) == 'move_part: after \'S2\' must be another part key or "start". Parts now: S1, S2, S3, S4'
    assert refused(d, call("move_part", k1, part="S2", after="S9")).startswith("move_part: after 'S9' must be another part key")
    assert refused(d, call("move_part", k1, part="S2", after="S1")) == "move_part: S2 (Extras) is already right after S1 (Technical response)"
    assert applied(d, call("move_part", k1, part="S2", after="S4")) == "Moved S2 (Extras) to right after S4 (Certification form)"
    assert d.keys() == ["S1", "S3", "S4", "S2"]
    refresh(d)
    assert d.findings[k1]["state"] == "fixed"


def test_move_part_to_the_start_and_inside_a_group():
    d = refreshed(groups=[{"key": "V1", "title": "Volume 1", "parts": ["S3", "S4"]}])
    k = ids(d)["K2"]
    assert refused(d, call("move_part", k, part="S3", after="S1")) == (
        "move_part: S3 (Pricing) is in Volume 1 and S1 (Technical response) is in no group; a move may not put a part into or out of a group. "
        "Name a part of the same group")
    assert refused(d, call("move_part", k, part="S3", after="start")) == "move_part: S3 (Pricing) is already first"
    assert applied(d, call("move_part", k, part="S4", after="start")) == "Moved S4 (Certification form) to the start"
    assert d.keys() == ["S1", "S2", "S4", "S3"] and d.groups[0]["parts"] == ["S4", "S3"]


def test_move_part_to_the_start_with_no_other_part_in_its_class():
    d = refreshed(groups=[{"key": "V1", "title": "Volume 1", "parts": ["S3"]}])
    assert refused(d, call("move_part", ids(d)["K1"], part="S3", after="start")) == "move_part: S3 (Pricing) has no other part to move before"


# ---- merge_parts
def test_merge_parts_joins_the_sources_items_files_and_words_of_two_parts():
    d = refreshed()
    k = ids(d)["K1"]
    assert refused(d, call("merge_parts", k, keep="S1", drop="S1")) == "merge_parts: keep and drop are the same part. Send two different part keys"
    assert refused(d, call("merge_parts", k, keep="S1", drop="S77")) == "merge_parts: drop 'S77' is not a part. Parts now: S1, S2, S3, S4"
    d.placements["R3"]["places"] = ["S3"]
    assert applied(d, call("merge_parts", k, keep="S1", drop="S3")) == "Merged S3 into S1 (Technical response); 1 item(s) now placed at S1"
    assert d.part("S1")["from"] == ["P1", "P2"] and d.placements["R3"]["places"] == ["S1"] and d.gone == {"S3": "S1"}
    assert d.part("S1")["buyer_words"] == "Answer the scope / see Section 4 for the scope of work"
    assert d.returned_as[0]["parts"] == ["S1"] and d.keys() == ["S1", "S2", "S4"]


def test_merging_a_proposed_part_into_a_buyers_part_or_the_other_way():
    d = refreshed()
    k = ids(d)["K1"]
    assert applied(d, call("merge_parts", k, keep="S2", drop="S3")).endswith("; S2 is now the buyer's part")
    assert d.part("S2")["proposed"] is False
    d = refreshed()
    applied(d, call("merge_parts", ids(d)["K1"], keep="S1", drop="S2"))
    assert d.part("S1")["proposed"] is False


def test_merge_parts_refuses_parts_of_different_groups():
    d = refreshed(groups=[{"key": "V1", "title": "Volume 1", "parts": ["S3", "S4"]}])
    assert refused(d, call("merge_parts", ids(d)["K2"], keep="S1", drop="S3")) == (
        "merge_parts: S1 (Technical response) is in no group and S3 (Pricing) is in Volume 1. "
        "Only parts of the same group can be merged; settle the finding another way")


def test_merging_two_parts_carries_the_main_place_and_the_evaluation_statements_of_the_dropped_part():
    d = with_criterion()
    d.placements["R2"] = placed("S3", "S1")  # main at the dropped part, also at the kept one
    d.placements["R3"] = placed("S3", "S4")  # main at the dropped part, also elsewhere
    applied(d, call("merge_parts", ids(d)["K1"], keep="S1", drop="S3"))
    assert d.placements["R2"] == placed("S1") and d.placements["R3"] == placed("S1", "S4")
    assert d.placements["R6"] == placed("S1", "S4") and d.placements["C1"] == placed("S1", main="")
    assert "criteria" not in d.part("S1")


# ---- remove_part and add_part
def test_remove_part_takes_out_a_proposed_part_and_says_where_its_items_go():
    d = refreshed()
    k2 = ids(d)["K2"]
    assert refused(d, call("remove_part", k2, part="S1")) == (
        "remove_part: S1 (Technical response) is one of the buyer's parts: merge it or mark it as returned in a file instead")
    assert applied(d, call("remove_part", k2, part="S2")) == "Removed the proposed part S2"
    assert d.keys() == ["S1", "S3", "S4"]


def test_remove_part_with_items_needs_items_to():
    d = refreshed()
    k2 = ids(d)["K2"]
    d.placements["R3"] = placed("S2")
    d.placements["R4"] = placed("S1", "S2")
    assert refused(d, call("remove_part", k2, part="S2")) == (
        'remove_part: 2 item(s) are placed at S2 (Extras) (R3, R4). Send items_to: another part key or "whole"')
    assert refused(d, call("remove_part", k2, part="S2", items_to="S2")) == (
        'remove_part: items_to \'S2\' must be another existing part key or "whole". Parts now: S1, S3, S4')
    assert refused(d, call("remove_part", k2, part="S2", items_to="whole")) == (
        'remove_part: "whole" stands alone, but R4 also sit(s) at another place. Send items_to as a part key')
    assert applied(d, call("remove_part", k2, part="S2", items_to="S3")) == "Removed the proposed part S2; 2 item(s) moved to S3"
    assert d.placements["R3"] == placed("S3") and d.placements["R4"] == placed("S1", "S3") and d.gone == {"S2": "S3"}


def test_remove_part_to_whole_and_the_refusals_about_the_buyers_items_and_files():
    d = refreshed()
    k2 = ids(d)["K2"]
    d.placements["R3"] = placed("S2")
    d.placements["C2"] = placed("S2", main="")
    d.items_info["C2"] = {"heading": "", "text": "c", "kind": "criterion"}
    assert applied(d, call("remove_part", k2, part="S2", items_to="whole")).endswith("2 item(s) moved to whole")
    assert d.placements["R3"] == placed("whole") and d.placements["C2"] == placed("whole", main="") and d.gone == {}
    d = refreshed()
    d.part("S2")["from"] = ["P1"]
    assert refused(d, call("remove_part", ids(d)["K2"], part="S2")) == (
        "remove_part: S2 (Extras) carries the buyer's items P1; merge it into another part instead")
    d = refreshed()
    d.returned_as.append({"label": "P7", "name": "x.docx", "parts": ["S2"], "why": "y"})
    assert refused(d, call("remove_part", ids(d)["K2"], part="S2")) == "remove_part: a returned file is named as answering S2 (Extras); settle that first"


def test_add_part_adds_a_proposed_part_and_refuses_a_bad_title_kind_or_place():
    d = refreshed()
    k = ids(d)["K1"]
    assert refused(d, call("add_part", k, title="pricing", kind="section", after="end")) == (
        "add_part: a part titled 'pricing' already exists. Use another title, or settle the finding another way")
    assert refused(d, call("add_part", k, title="New", kind="video", after="end")) == "add_part: kind 'video' is not one of section, form, attachment, table"
    assert refused(d, call("add_part", k, title="New", kind="section", after="S99")) == (
        'add_part: after \'S99\' must be a part key, "start" or "end". Parts now: S1, S2, S3, S4')
    assert refused(d, call("add_part", k, title=" ", kind="section", after="end")) == "add_part: title must be a non-empty text"
    assert applied(d, call("add_part", k, title=" Risk register ", kind="table", after="S1")) == (
        "Added the proposed table S5 (Risk register) after S1 (Technical response)")
    assert d.keys() == ["S1", "S5", "S2", "S3", "S4"] and d.part("S5")["proposed"] is True and d.part("S5")["from"] == []
    assert applied(d, call("add_part", k, title="First", kind="form", after="start")).endswith("at the start") and d.keys()[0] == "S6"
    assert applied(d, call("add_part", k, title="Last", kind="attachment", after="end")).endswith("at the end") and d.keys()[-1] == "S7"


def test_add_part_refuses_a_place_inside_a_group():
    d = refreshed(groups=[{"key": "V1", "title": "Volume 1", "parts": ["S3", "S4"]}])
    assert refused(d, call("add_part", ids(d)["K2"], title="New", kind="section", after="S3")) == (
        'add_part: S3 (Pricing) is inside a group, and a new part cannot be put into a group. Use "end" or a part that is in no group')


# ---- set_returned_as
def test_set_returned_as_turns_a_form_into_the_file_other_parts_are_returned_as():
    d = refreshed()
    k = ids(d)["K3"]

    def fields(**kw):
        return call("set_returned_as", k, **{"file_part": "S4", "parts": ["S3"], "name": "Cert.docx", "why": "Complete form to answer Pricing",
                                              "items_to": "S3", **kw})

    assert refused(d, fields(file_part="S1")) == (
        "set_returned_as: S1 (Technical response) is a section, not a form, attachment or table. "
        "Only a file the buyer wants completed or attached can be marked as a returned file")
    assert refused(d, fields(parts=[])) == 'set_returned_as: parts must be a non-empty list of part keys, for example ["S5"]'
    assert refused(d, fields(parts=["S4"])) == "set_returned_as: parts must be other existing parts, each once; wrong: S4. Parts now: S1, S2, S3"
    assert refused(d, fields(parts=["S3", "S3"])) == "set_returned_as: parts must be other existing parts, each once; wrong: a repeat. Parts now: S1, S2, S3"
    assert refused(d, fields(name=" ")) == "set_returned_as: name must be a non-empty text"
    assert refused(d, fields(items_to="S1")) == (
        "set_returned_as: items_to 'S1' must be one of the parts you named (S3): it is where the items placed at the file go")
    d.placements["R4"] = placed("S4", "S1")
    assert applied(d, fields()) == "S4 is no longer a part: it is the file 'Cert.docx' that answers S3; 2 item(s) now at S3"
    assert d.keys() == ["S1", "S2", "S3"] and d.gone == {"S4": "S3"}
    assert d.placements["R6"] == placed("S1", "S3") and d.placements["R4"] == placed("S3", "S1")  # the main place goes with the file
    assert d.returned_as[-1] == {"label": "P3", "name": "Cert.docx", "parts": ["S3"], "why": "Complete form to answer Pricing"}
    assert d.part("S3")["buyer_words"] == "see Section 4 for the scope of work / complete the form"
    assert d.returned_names("S3") == [PRICE_SHEET, "Cert.docx"]


def test_set_returned_as_refuses_a_proposed_part_and_a_file_that_is_itself_answered_by_a_file():
    d = refreshed()
    k = ids(d)["K3"]
    d.part("S4")["proposed"] = True
    assert refused(d, call("set_returned_as", k, file_part="S4", parts=["S3"], name="n", why="w", items_to="S3")) == (
        "set_returned_as: S4 (Certification form) is a proposed part, not the buyer's: remove it with remove_part instead")
    d.part("S4")["proposed"] = False
    d.returned_as.append({"label": "P8", "name": "z.docx", "parts": ["S4"], "why": "w"})
    assert refused(d, call("set_returned_as", k, file_part="S4", parts=["S3"], name="n", why="w", items_to="S3")) == (
        "set_returned_as: S4 (Certification form) is itself named as a part answered by a returned file; settle that finding first or use another tool")


# ---- add_place, remove_place, move_items
def test_add_place_mentions_items_at_one_more_place_and_refuses_what_cannot_be_added():
    d = refreshed(groups=[{"key": "V1", "title": "Volume 1", "parts": ["S3", "S4"]}])
    k = ids(d)["K3"]
    d.placements["R3"] = {"places": [], "main": "", "status": "left out", "reason": "x"}
    d.placements["R7"] = placed("whole")
    assert refused(d, call("add_place", k, labels=[], to="S2")) == 'add_place: labels must be a non-empty list of item labels, for example ["R12", "R13"]'
    assert refused(d, call("add_place", k, labels=["R1", "R1"], to="S2")) == "add_place: a label is repeated in labels (R1). Name each item once"
    assert refused(d, call("add_place", k, labels=["R1"], to="S99")) == "add_place: to 'S99' is not a part or a group. Choose one of: S1, S2, S3, S4, V1"
    assert refused(d, call("add_place", k, labels=["R1"], to="whole")) == (
        'add_place: to "whole" stands alone; use move_items to send an item to the whole response')
    assert refused(d, call("add_place", k, labels=["R99"], to="S2")) == "add_place: R99 is not an item that is placed anywhere. Use item labels from the findings"
    assert refused(d, call("add_place", k, labels=["R3"], to="S2")) == (
        "add_place: R3 sit(s) nowhere now, so there is no place to add to. Settle the finding another way, or ask the customer")
    assert refused(d, call("add_place", k, labels=["R1", "R6"], to="S4")) == (
        "add_place: R6 already sit(s) at S4 (Certification form); nothing was applied. Send only items that do not sit there")
    assert refused(d, call("add_place", k, labels=["R7"], to="S2")) == (
        'add_place: R7 sit(s) at "whole", which stands alone, so no part can be added. Settle the finding another way')
    assert refused(d, call("add_place", k, labels=["R1"])).startswith("add_place: missing to. Send {")
    assert refused(d, call("add_place", k, labels=["R1"], to="S3", buyer_words=GOOD)) == "add_place: buyer_words is only for main: true"
    assert refused(d, call("add_place", k, labels=["R1"], to="S3", main=False)) == "add_place: main must be true, or left out"
    assert refused(d, call("add_place", k, labels=["R1"], to="S3", main="yes", buyer_words=GOOD)) == "add_place: main must be true, or left out"
    assert applied(d, call("add_place", k, labels=["R1", "R5"], to="S3")) == "Also mentioned 2 item(s) (R1, R5) at S3 (Pricing)"
    assert applied(d, call("add_place", k, labels=["R1"], to="V1")) == "Also mentioned 1 item(s) (R1) at V1"
    assert d.placements["R1"] == placed("S1", "S3", "V1") and d.placements["R5"] == placed("S1", "S3") and d.n_added == 3
    assert "buyer_words" not in d.changes[-1]
    refresh(d)
    assert d.findings[k]["labels"] == ["R6"]  # R5 now sits at S3; R6 still does not


def test_add_place_with_main_makes_the_place_the_main_one_and_the_old_main_place_keeps_a_mention():
    d = refreshed()
    k = ids(d)["K3"]
    missing = ("add_place: making S3 the main place needs the buyer's words that say the items are answered there, copied exactly "
               '("buyer_words"); to mention them there only, leave main out')
    assert refused(d, call("add_place", k, labels=["R5"], to="S3", main=True)) == missing
    assert refused(d, call("add_place", k, labels=["R5"], to="S3", main=True, buyer_words=" ")) == missing
    assert refused(d, call("add_place", k, labels=["R5"], to="S3", main=True, buyer_words="Section 4")).endswith("(at least 12 characters)")
    assert refused(d, call("add_place", k, labels=["R5"], to="S1", main=True, buyer_words=GOOD)) == (
        "add_place: S1 (Technical response) is already the main place of R5; nothing was applied. Send only items whose main place is elsewhere")
    assert d.placements["R5"] == placed("S1")
    assert applied(d, call("add_place", k, labels=["R5", "R6"], to="S4", main=True, buyer_words=GOOD)) == (
        f'Made S4 (Certification form) the main place of 2 item(s) (R5, R6); their old main place keeps a mention (the buyer\'s words: "{GOOD}")')
    assert d.placements["R5"] == placed("S1", "S4", main="S4") and d.placements["R6"] == placed("S1", "S4", main="S4")  # R6 was mentioned there
    assert d.n_added == 1 and d.changes[-1]["buyer_words"] == GOOD and d.changes[-1]["found_in"] == "d1:u2"


def test_remove_place_takes_a_mention_out_of_one_part_when_the_buyers_words_show_it():
    d = refreshed()
    k = ids(d)["K3"]
    d.placements["R2"] = placed("S1", "S2")
    far = "Pricing is set out in Section 4 and the price sheet must be completed. Hello"
    assert refused(d, call("remove_place", k, labels=["R2"], buyer_words=GOOD, **{"from": "S9"})) == (
        'remove_place: from \'S9\' is not a part, a group or "whole". Choose one of: S1, S2, S3, S4, whole')
    assert refused(d, call("remove_place", k, labels=["R404"], buyer_words=GOOD, **{"from": "S1"})).startswith("remove_place: R404 is not an item")
    assert refused(d, call("remove_place", k, labels=["R2"], buyer_words=GOOD, **{"from": "S3"})) == (
        "remove_place: not placed at S3: R2 is at S1, S2. Send from as a place the item is at now")
    assert refused(d, call("remove_place", k, labels=["R2"], **{"from": "S2"})) == (
        "remove_place: taking an item out of a part needs the buyer's words that show it does not belong there, copied exactly "
        '("buyer_words"). When the documents do not settle it, ask the customer, or leave the item where it is')
    assert refused(d, call("remove_place", k, labels=["R2"], buyer_words="Section 4", **{"from": "S2"})).endswith("(at least 12 characters)")
    assert refused(d, call("remove_place", k, labels=["R2"], buyer_words=far, **{"from": "S2"})).startswith('remove_place: buyer_words "Pricing is set out')
    quote = 'PRICING is set out in Section 4 and the price "sheet" - Tab 2 - must be completed'
    assert applied(d, call("remove_place", k, labels=["R2"], buyer_words=quote, **{"from": "S2"})) == (
        f'Took 1 item (R2) out of S2 (Extras) (the buyer\'s words: "{quote}")')
    assert d.placements["R2"] == placed("S1") and d.n_removed == 1 and "R2" in d.moved


def test_remove_place_refuses_the_main_place():
    d = refreshed()
    k = ids(d)["K3"]
    d.placements["R2"] = placed("S1", "S2")
    for labels in (["R1"], ["R2", "R6"]):
        assert refused(d, call("remove_place", k, labels=labels, buyer_words=GOOD, **{"from": "S1"})) == (
            f"remove_place: S1 is the main place of {', '.join(labels)}; move the main place with move_items and the buyer's words, or leave it")
    assert d.placements["R2"] == placed("S1", "S2") and d.placements["R6"] == placed("S1", "S4")


def test_move_items_takes_items_from_one_place_to_another_with_the_buyers_words():
    d = refreshed()
    k = ids(d)["K3"]

    def mv(**kw):
        return call("move_items", k, **{"labels": ["R5"], "from": "S1", "to": "S4", "buyer_words": GOOD, **kw})

    miss = ("move_items: taking an item out of a part needs the buyer's words that show it does not belong there, copied exactly "
            '("buyer_words"). To place it somewhere as well, use add_place; when the documents do not settle it, ask the customer')
    assert refused(d, mv(labels=[])) == 'move_items: labels must be a non-empty list of item labels, for example ["R12", "R13"]'
    assert refused(d, mv(labels=["R5", "R5"])) == "move_items: a label is repeated in labels (R5). Name each item once"
    assert refused(d, mv(to=3)) == 'move_items: from and to must each be one place: a part key, a group key or "whole"'
    assert refused(d, mv(to="S1")) == "move_items: from and to are the same place. Name the place the items are at now, and the place they should go to"
    assert refused(d, mv(to="S77")) == 'move_items: to \'S77\' is not a part, a group or "whole". Choose one of: S1, S2, S3, S4, whole'
    assert refused(d, mv(to="S3")) == (
        f'move_items: S3 (Pricing) is returned as the file "{PRICE_SHEET}", whose content was not given: items cannot be taken out of S1 into it. '
        "Use add_place to place them there as well, or ask the customer")
    assert refused(d, {**mv(), "buyer_words": ""}) == miss
    assert refused(d, {k_: v for k_, v in mv().items() if k_ != "buyer_words"}) == miss
    assert refused(d, mv(buyer_words="some words that are not there at all")).startswith('move_items: buyer_words "some words')
    assert refused(d, mv(labels=["R5", "R99"], **{"from": "S3"})).startswith("move_items: R99 is not an item that is placed anywhere")
    assert refused(d, mv(**{"from": "S2"})) == "move_items: not placed at S2: R5 is at S1. Send from as a place the item is at now"
    assert refused(d, mv(labels=["R6"], to="whole")) == (
        'move_items: "whole" stands alone, but R6 also sit(s) at another place. Send those items to a part, or leave them out')
    assert applied(d, mv()) == f'Moved 1 item(s) (R5) from S1 (Technical response) to S4 (Certification form) (the buyer\'s words: "{GOOD}")'
    assert d.placements["R5"] == placed("S4") and d.n_moved == 1 and "R5" in d.moved
    assert applied(d, mv(labels=["R1"], to="whole", **{"from": "S1"})).startswith("Moved 1 item(s) (R1) from S1")
    assert d.placements["R1"] == placed("whole")


def test_move_items_carries_the_main_place_only_when_it_moves_from_it():
    d = refreshed()
    k = ids(d)["K3"]
    d.placements["R2"] = placed("S1", "S2")
    d.placements["R3"] = placed("S2", "S1")
    applied(d, call("move_items", k, labels=["R2", "R3", "R6"], to="S4", buyer_words=GOOD, **{"from": "S1"}))
    assert d.placements["R2"] == placed("S4", "S2")  # S1 was its main place: S4 is now
    assert d.placements["R3"] == placed("S2", "S4")  # S1 was a mention: its main place stays S2
    assert d.placements["R6"] == placed("S4")  # it was mentioned at S4 already: one place, the main one


def test_move_items_lists_six_labels_and_then_dots():
    d = refreshed(placements={f"R{i}": placed("S1") for i in range(1, 9)},
                  items_info={f"R{i}": {"heading": "", "text": "", "kind": "requirement"} for i in range(1, 9)})
    msg = applied(d, call("move_items", ids(d)["K2"], labels=[f"R{i}" for i in range(1, 9)], to="S4", buyer_words=GOOD, **{"from": "S1"}))
    assert msg.startswith("Moved 8 item(s) (R1, R2, R3, R4, R5, R6, ...) from S1")


# ---- the criteria fix
@pytest.mark.parametrize("tool, fields", [
    ("move_items", {"labels": ["C1"], "from": "S1", "to": "S4", "buyer_words": GOOD}),
    ("add_place", {"labels": ["C1"], "to": "S4"}),
    ("remove_place", {"labels": ["C1"], "from": "S1", "buyer_words": GOOD}),
])
def test_the_item_tools_refuse_a_scoring_criterion(tool, fields):
    d = with_criterion()
    msg = refused(d, call(tool, ids(d)["K3"], **fields))
    assert msg == (f"{tool}: C1 is an evaluation statement; the placing step decides which parts it scores, and the item "
                   "tools do not move it. Settle the finding another way.")
    assert d.placements["C1"] == placed("S1", "S3", main="")


def test_a_criterion_among_other_items_refuses_the_whole_call_and_nothing_is_applied():
    d = with_criterion()
    assert "C1 is an evaluation statement" in refused(d, call("add_place", ids(d)["K3"], labels=["R1", "C1"], to="S3"))
    assert d.placements["R1"] == placed("S1")


# ---- ask_customer
MENTION = {"tool": "add_place", "labels": ["R5", "R6"], "to": "S3"}
MOVE = {"tool": "move_items", "labels": ["R5"], "from": "S1", "to": "S4", "buyer_words": GOOD}
SIDES = ["Pricing is set out in Section 4", "Title: Cover Letter / Required content"]


def question(finding, **over):
    """A full question for finding K3 (S3 points to Section 4; R5 and R6 come from it): mention them at S3, move R5 to S4, or leave."""
    return call("ask_customer", finding, **{
        "question": "Where are the Section 4 items answered?", "found": "The pricing part points to Section 4, whose items sit elsewhere.",
        "buyer_words": SIDES, "why_open": "The pricing words name Section 4 but the cover letter row names the same items.",
        "options": [{"text": "Mention them in the pricing part too", "change": MENTION},
                    {"text": "Answer R5 in the certification form", "change": MOVE},
                    {"text": "Keep the outline as it is", "change": None}], **over})


def test_ask_customer_tries_every_change_on_a_copy_and_stores_the_full_question():
    d = refreshed()
    k = ids(d)["K3"]
    before = d.snapshot()
    assert applied(d, question(k)) == ("Asked the customer: Where are the Section 4 items answered? Options: 1 Mention them in the pricing part too; "
                                       "2 Answer R5 in the certification form; 3 Keep the outline as it is")
    assert d.snapshot() == before and d.n_added == d.n_moved == 0 and d.moved == set()  # the trial runs left the draft as it was
    assert d.findings[k]["state"] == "asked" and d.findings[k]["reason"] == "because"
    assert d.questions == [{
        "finding": k, "question": "Where are the Section 4 items answered?",
        "found": "The pricing part points to Section 4, whose items sit elsewhere.",
        "buyer_words": [{"words": SIDES[0], "found_in": "d1:u2"}, {"words": SIDES[1], "found_in": "d1:u3"}],
        "why_open": "The pricing words name Section 4 but the cover letter row names the same items.",
        "options": [{"key": "1", "text": "Mention them in the pricing part too", "change": MENTION,
                     "did": "Also mentioned 2 item(s) (R5, R6) at S3 (Pricing)"},
                    {"key": "2", "text": "Answer R5 in the certification form", "change": MOVE,
                     "did": f'Moved 1 item(s) (R5) from S1 (Technical response) to S4 (Certification form) (the buyer\'s words: "{GOOD}")'},
                    {"key": "3", "text": "Keep the outline as it is", "change": None, "did": ""}],
        "reason": "because"}]
    json.dumps(d.questions)


def opt(change, text="Choosing this changes the outline"):
    return {"text": text, "change": change}


T = "ask_customer"
OPTIONS = f'{T}: options must be 2 to 4 objects {{"text": ..., "change": a tool call or null}}; got '
SOURCES = " of a buyer document, one heading, or the buyer's words shown for one part"
EDIT = "merge_parts, move_part, move_items, add_place, remove_place, set_returned_as, add_part, remove_part, rename_part"


@pytest.mark.parametrize("over, message", [
    ({"question": "Where?"}, f"{T}: question: it is 6 characters; give 10 to 200, one short question"),
    ({"question": "Where are the items answered"}, f'{T}: question: must end with "?"; ask one question the buttons answer, for example "Which part answers this?"'),
    ({"found": 3}, f"{T}: found must be a non-empty text"),
    ({"found": "  "}, f"{T}: found must be a non-empty text"),
    ({"found": "too short"}, f"{T}: found: it is 9 characters; give 10 to 400"),
    ({"why_open": "x" * 401}, f"{T}: why_open: it is 401 characters; give 10 to 400"),
    ({"buyer_words": "Pricing is set out in Section 4"}, f"{T}: buyer_words must be a list of 1 to 4 exact quotes from the buyer's documents, the words on each side"),
    ({"buyer_words": []}, f"{T}: buyer_words must be a list of 1 to 4 exact quotes from the buyer's documents, the words on each side"),
    ({"buyer_words": [GOOD] * 5}, f"{T}: buyer_words must be a list of 1 to 4 exact quotes from the buyer's documents, the words on each side"),
    ({"buyer_words": [GOOD, 4]}, f"{T}: buyer_words must be a list of 1 to 4 exact quotes from the buyer's documents, the words on each side"),
    ({"buyer_words": [GOOD, "the supplier must deliver tea"]},
     f'{T}: buyer_words 2: buyer_words "the supplier must deliver tea…" is not in the buyer\'s documents: copy the words exactly from one line'
     f"{SOURCES}"),
    ({"buyer_words": ["Section 4"]}, f'{T}: buyer_words 1: buyer_words "Section 4…" is not in the buyer\'s documents: copy the words exactly '
                                     f"from one line{SOURCES} (at least 12 characters)"),
    ({"options": "S1, S3"}, OPTIONS + "0"),
    ({"options": [opt(MENTION)]}, OPTIONS + "1"),
    ({"options": [opt(None)] + [opt({**MENTION, "to": f"S{i}"}) for i in range(1, 5)]}, OPTIONS + "5"),
    ({"options": [opt(MENTION), "S3"]}, OPTIONS + "1"),
    ({"options": [opt(MENTION), {"text": "Keep the outline as it is"}]}, f"{T}: option 2: fields are text and change, nothing else"),
    ({"options": [opt(MENTION), {**opt(None), "key": "2"}]}, f"{T}: option 2: fields are text and change, nothing else"),
    ({"options": [opt(MENTION, "Mention"), opt(None)]}, f"{T}: option 1: text is 7 characters; give 10 to 200 saying what choosing it means"),
    ({"options": [opt(MENTION), opt(None, 5)]}, f"{T}: option 2: text is 0 characters; give 10 to 200 saying what choosing it means"),
    ({"options": [opt(None), opt(MENTION), opt(None)]}, f"{T}: options: at most one option keeps the outline as it is (change null); 2 do"),
    ({"options": [opt(MENTION), opt(MOVE), opt({"to": "S3", "labels": ["R5", "R6"], "tool": "add_place"})]},
     f"{T}: options 1 and 3 make the same change; every option must differ"),
    ({"options": [opt(MENTION), opt({"tool": "ask_customer"})]},
     f"{T}: option 2: change: 'ask_customer' is not an edit tool; use one of {EDIT}, or null to keep the outline as it is"),
    ({"options": [opt(MENTION), opt({"labels": ["R5"]})]},
     f"{T}: option 2: change: None is not an edit tool; use one of {EDIT}, or null to keep the outline as it is"),
    ({"options": [opt(MENTION), opt("S3")]},
     f"{T}: option 2: change: 'S3' is not an edit tool; use one of {EDIT}, or null to keep the outline as it is"),
    ({"options": [opt(MENTION), opt({**MOVE, "finding": "K3"})]}, f"{T}: option 2: change must not carry finding or reason: they are this question's"),
    ({"options": [opt(MENTION), opt({**MOVE, "reason": "r"})]}, f"{T}: option 2: change must not carry finding or reason: they are this question's"),
    ({"options": [opt({"tool": "add_place", "labels": ["R1"], "to": "S2"}), opt(None)]},
     f"{T}: option 1: change acts on none of the parts or items of finding {{k}} (S3, R5, R6); a choice must settle this finding"),
    ({"options": [opt(None), opt({**MENTION, "to": "S9"})]},
     f"{T}: option 2: its change would be refused: add_place: to 'S9' is not a part or a group. Choose one of: S1, S2, S3, S4"),
    ({"options": [opt(None), opt({**MOVE, "buyer_words": "words that are not anywhere"})]},
     f'{T}: option 2: its change would be refused: move_items: buyer_words "words that are not anywhere…" is not in the buyer\'s documents: '
     f"copy the words exactly from one line{SOURCES}"),
    ({"options": [opt(None), opt({**MENTION, "extra": 1})]},
     f"{T}: option 2: its change would be refused: add_place: extra is not a field of this tool. Send "
     '{"tool": "add_place", "finding": "<id of an open finding>", "reason": "<why>", "labels": ..., "to": ..., optional "main": ..., '
     'optional "buyer_words": ...}'),
])
def test_every_refusal_of_ask_customer(over, message):
    d = refreshed()
    k = ids(d)["K3"]
    before = d.snapshot()
    assert refused(d, question(k, **over)) == message.replace("{k}", k)
    assert d.snapshot() == before and d.questions == [] and d.findings[k]["state"] == "open" and len(d.refusals) == 1


def test_ask_customer_refuses_a_change_that_leaves_the_outline_as_it_is(monkeypatch):
    d = refreshed()
    k = ids(d)["K3"]
    monkeypatch.setitem(TOOLS, "move_part", lambda draft, a: "did nothing")
    assert refused(d, question(k, options=[opt(None), opt({"tool": "move_part", "part": "S3", "after": "S1"})])) == (
        f"{T}: option 2: its change leaves the outline as it is; use change null for that option")


def test_ask_customer_refuses_a_finding_the_customer_already_answered():
    d = refreshed()
    k = ids(d)["K3"]
    d.findings[k]["answer"] = {"question": "q", "text": "1"}
    assert refused(d, question(k)) == (f"{T}: the customer already answered this finding: settle it by their answer with the other tools, "
                                       "or call no_change with the reason")


def test_one_question_a_finding():
    d = refreshed()
    k = ids(d)["K3"]
    applied(d, question(k))
    d.findings[k]["state"] = "open"
    assert refused(d, question(k, options=[opt(MOVE), opt(None)])) == f"{T}: finding {k} already has a question; one question per finding"


def test_the_same_choice_is_asked_once_whatever_the_order_and_text_of_its_options():
    d = refreshed()
    i = ids(d)
    applied(d, question(i["K3"]))
    other = call("ask_customer", i["K2"], question="Is the extras part needed?", found="The extras part is proposed and holds nothing.",
                 buyer_words=SIDES, why_open="Nothing in the documents says what the extras part is for.",
                 options=[opt({**MOVE, "to": "S2"}, "Answer R5 in the extras part"), opt({"tool": "remove_part", "part": "S2"}, "Take out the extras part")])
    assert applied(d, other).startswith("Asked the customer: Is the extras part needed?")
    assert len(d.questions) == 2  # another choice: asked
    d.findings[i["K1"]]["labels"] = ["R5", "R6"]  # so that the same changes act on this finding too
    same = {**other, "finding": i["K1"], "options": [opt(MOVE, "Answer R5 in the certification form please"),
                                                     opt(dict(reversed(list(MENTION.items()))), "Mention them in the pricing part, too"),
                                                     opt(None, "Leave the outline alone")]}
    assert refused(d, same) == (f"{T}: the customer is already asked the same choice (finding {i['K3']}); one question per choice. "
                                "This finding waits on the same answer: call no_change for it with that as the reason.")
    assert len(d.questions) == 2


def test_ask_customer_quotes_the_buyers_words_a_part_shows_though_code_joined_them_from_several_lines():
    """The real call shape (first real run, 2026-12-07): the agent quotes the buyer's words the parts list shows for a form part,
    which code joined from the buyer's lines; found in that part, recorded by its key. A heading quotes by its ref."""
    d = with_form()
    k = ids(d)["K3"]
    assert f"S5 | 7. Social value form | form | buyer's | none | 0 | 0 | none | {FORM_WORDS}" in message(d, 1, []).split("\n")
    assert applied(d, ask_k3(k, [JOINED, FORM_WORDS, HEADING, GOOD])).startswith("Asked the customer: Where are the Section 4 items answered?")
    assert d.questions[0]["buyer_words"] == [{"words": JOINED, "found_in": "S5"}, {"words": FORM_WORDS, "found_in": "S5"},
                                             {"words": HEADING, "found_in": "H2"}, {"words": GOOD, "found_in": "d1:u2"}]


MARKS = " has quotation marks around it: send the words alone, without quotation marks around them"


@pytest.mark.parametrize("words", [f"“{JOINED}”", f'"{JOINED}"', f"‘{JOINED}’", f"  “{JOINED}”  "])
def test_ask_customer_refuses_the_buyers_words_sent_with_quotation_marks_around_them_and_says_so(words):
    d = with_form()
    k = ids(d)["K3"]
    assert refused(d, ask_k3(k, [GOOD, words])) == f'{T}: buyer_words 2: buyer_words "{words.strip()[:60]}…"{MARKS}'
    assert applied(d, ask_k3(k, [GOOD, JOINED]), turn=2).startswith("Asked the customer")


def test_the_tools_that_take_one_quote_refuse_quotation_marks_around_it_the_same_way():
    d = with_form()
    k = ids(d)["K3"]
    move = call("move_items", k, labels=["R5"], **{"from": "S1"}, to="S4", buyer_words=f"“{GOOD}”")
    assert refused(d, move) == f'move_items: buyer_words "“{GOOD}”…"{MARKS}'
    assert refused(d, call("remove_place", k, labels=["R6"], **{"from": "S4"}, buyer_words=f"“{GOOD}”")) == (
        f'remove_place: buyer_words "“{GOOD}”…"{MARKS}')
    assert refused(d, call("add_place", k, labels=["R5"], to="S3", main=True, buyer_words=f"“{GOOD}”")) == f'add_place: buyer_words "“{GOOD}”…"{MARKS}'


def test_quotation_marks_that_are_the_buyers_own_are_kept_and_words_found_nowhere_are_still_refused():
    d = with_form()
    k = ids(d)["K3"]
    assert refused(d, ask_k3(k, ["“the supplier must deliver tea”"])) == (
        f'{T}: buyer_words 1: buyer_words "“the supplier must deliver tea”…" is not in the buyer\'s documents: copy the words exactly from one line'
        f"{SOURCES}")
    assert refused(d, ask_k3(k, ["completed Annex B / 3. Return the signed declaration and the price"]), turn=2).endswith(SOURCES)
    applied(d, ask_k3(k, [MARKED_LINE]), turn=3)
    assert d.questions[0]["buyer_words"] == [{"words": MARKED_LINE, "found_in": "d1:u7"}]


# ---- no_change and read_section
def test_no_change_leaves_a_finding_with_the_reason():
    d = refreshed()
    k = ids(d)["K2"]
    assert applied(d, call("no_change", k, reason="the part is wanted")) == f"Left {k} as it is: the part is wanted"
    assert d.findings[k]["state"] == "left" and d.findings[k]["reason"] == "the part is wanted"


def test_read_section_brings_back_the_lines_of_one_heading_and_nothing_is_recorded_as_a_change():
    d = refreshed()
    kind, text = apply(d, {"tool": "read_section", "heading": "H1"}, 1)
    assert kind == "read" and text.split("\n") == ["H1 Intro: 3 of 3 lines", "u1 | hello", f"u2 | {d.units_by_doc[1][1]['text']}",
                                                   "u3 | Sec.: Tab 1 / Title: Cover Letter / Required content: confirms R1"]
    assert d.changes == []
    assert refused(d, {"tool": "read_section", "heading": "H77"}) == "read_section: not a heading ref you were given"
    assert refused(d, {"tool": "read_section"}).startswith("read_section: missing heading. Send {")


def test_read_section_cuts_a_long_section_at_the_line_limit():
    units = {1: [{"id": f"u{i}", "text": "x" * 700, "section": "Intro"} for i in range(130)]}
    d = refreshed(units_by_doc=units)
    _, text = apply(d, {"tool": "read_section", "heading": "H1"}, 1)
    lines = text.split("\n")
    assert lines[0] == "H1 Intro: 120 of 130 lines" and len(lines) == 121 and len(lines[1]) == len("u0 | ") + 600


# ---- the customer's words
def customer(d, words="as the customer says"):
    """Finding I1 carries the customer's instruction."""
    d.findings["I1"] = instruction_finding("I1", words, d, what=WHAT_EDIT)
    return "I1"


def test_the_customers_words_stand_in_for_the_buyers_words_only_on_a_finding_that_carries_them():
    d = refreshed()
    k, i = ids(d)["K3"], customer(d, "answer R5 in the certification form")
    assert refused(d, call("move_items", k, labels=["R5"], to="S4", **{"from": "S1"})) == (
        "move_items: taking an item out of a part needs the buyer's words that show it does not belong there, copied exactly "
        '("buyer_words"). To place it somewhere as well, use add_place; when the documents do not settle it, ask the customer')
    assert applied(d, call("move_items", i, labels=["R5"], to="S4", **{"from": "S1"})) == (
        'Moved 1 item(s) (R5) from S1 (Technical response) to S4 (Certification form) (the customer\'s words: "answer R5 in the certification form")')
    assert d.changes[-1]["customer_words"] == "answer R5 in the certification form" and "buyer_words" not in d.changes[-1]
    assert d.changes[-1]["named"] == ["S1", "S4", "R5"]
    assert applied(d, call("add_place", i, labels=["R1"], to="S3", main=True)).startswith("Made S3 (Pricing) the main place of 1 item(s) (R1)")
    assert applied(d, call("remove_place", i, labels=["R6"], **{"from": "S4"})).startswith("Took 1 item (R6) out of S4 (Certification form) (the customer's")
    assert refused(d, call("remove_place", i, labels=["R1"], buyer_words="not the buyer's words at all", **{"from": "S1"})).startswith(
        'remove_place: buyer_words "not the buyer\'s words at all…" is not in the buyer\'s documents')  # words given are checked
    answered = refreshed()
    k3 = ids(answered)["K3"]
    answered.findings[k3].update(customer=True, answer={"text": "put R5 in the form"})
    assert applied(answered, call("move_items", k3, labels=["R5"], to="S4", **{"from": "S1"})).endswith('(the customer\'s words: "put R5 in the form")')


def test_the_customer_puts_an_item_that_sits_nowhere_into_a_part_and_the_check_does_not():
    d = refreshed()
    k, i = ids(d)["K3"], customer(d)
    d.placements["R3"] = {"places": [], "main": "", "status": "left out", "reason": "x"}
    d.items_info["R7"] = {"heading": "5 Extra", "text": "item 7", "kind": "requirement"}
    assert refused(d, call("add_place", k, labels=["R3"], to="S2")).startswith("add_place: R3 sit(s) nowhere now")
    assert refused(d, call("add_place", k, labels=["R7"], to="S2")) == (
        "add_place: R7 is not an item that is placed anywhere. Use item labels from the findings")
    assert refused(d, call("add_place", i, labels=["R3", "R6"], to="S4")).startswith("add_place: R6 already sit(s) at S4")
    assert d.placements["R3"]["places"] == []  # nothing was placed by the refused call
    assert applied(d, call("add_place", i, labels=["R3", "R7", "R1"], to="S2")) == (
        "Placed 2 item(s) (R3, R7) at S2 (Extras), where they are answered in full; Also mentioned 1 item(s) (R1) at S2 (Extras)")
    assert d.placements["R3"] == placed("S2") and d.placements["R7"] == placed("S2") and d.placements["R1"] == placed("S1", "S2")
    d.items_info["R8"] = {"heading": "", "text": "item 8", "kind": "requirement", "twin": "R3"}
    assert refused(d, call("add_place", i, labels=["R8"], to="S2")) == "add_place: R8 is placed as its pass/fail twin R3; send R3"
    d.items_info["C9"] = {"heading": "", "text": "how well", "kind": "criterion"}
    assert refused(d, call("add_place", i, labels=["C9"], to="S2")).startswith("add_place: C9 is an evaluation statement")


def test_set_guidance_is_not_a_repair_tool_but_the_kept_code_still_says_which_parts_follow_an_instruction():
    d = refreshed(groups=[{"key": "V1", "title": "Volume 1", "parts": ["S3", "S4"]}])
    k, i = ids(d)["K3"], customer(d)
    assert refused(d, call("set_guidance", i, part="S3")).startswith("'set_guidance' is not a tool. The tools are: ")
    assert "set_guidance" not in TOOL_FIELDS and "set_guidance" not in TOOLS
    # kept for the content-outline tool: the function itself, called directly
    with pytest.raises(Refuse, match="set_guidance: only for a finding of check I"):
        set_guidance(d, call("set_guidance", k, part="S3"))
    with pytest.raises(Refuse, match="part 'S9' is not a part, a group or \"whole\". Choose one of: S1, S2, S3, S4, V1, whole"):
        set_guidance(d, call("set_guidance", i, part="S9"))
    assert set_guidance(d, call("set_guidance", i, part="S3")) == "S3 (Pricing) will follow the customer's instruction I1 when its plan is written"
    assert set_guidance(d, call("set_guidance", i, part="V1")) == (
        "Every part of group V1 Volume 1 will follow the customer's instruction I1 when its plan is written")
    assert set_guidance(d, call("set_guidance", i, part="whole")) == "Every part will follow the customer's instruction I1 when its plan is written"
    assert d.snapshot() == refreshed(groups=d.groups).snapshot()


def test_done_settles_an_instruction_once_a_change_is_applied():
    d = refreshed()
    k, i = ids(d)["K3"], customer(d)
    assert refused(d, call("done", k)) == (
        "done: only for a finding of check I (an instruction of the customer); settle this finding with the tools, or no_change")
    assert refused(d, call("done", i)) == (
        "done: no change has been applied for I1 yet; carry the instruction out with the tools first, or call no_change with what stops "
        "it and what the customer could ask for instead")
    applied(d, call("add_place", i, labels=["R1"], to="S3"))
    assert applied(d, call("done", i, reason=" mentioned R1 in pricing ")) == "Carried out the customer's instruction I1: mentioned R1 in pricing"
    assert (d.findings[i]["state"], d.findings[i]["reason"]) == ("fixed", "mentioned R1 in pricing") and "named" not in d.changes[-1]
    again = refreshed()
    again.findings["I1"] = {**instruction_finding("I1", "mention R1 in pricing", again, what=WHAT_EDIT), "again": True}
    assert applied(again, call("done", "I1", reason="R1 is mentioned there already")).startswith("Carried out")  # handed back: it may hold


# ---- no_change: proposed parts the buyer's parts already hold are settled, never left
def proposed_pair_draft(*, check="K5", **over):
    """Two proposed parts S5 and S6 drawing on the same section, and a buyer's part S1 whose words point to it."""
    from test_outline_findings import proposed_pair
    d = proposed_pair([("R2", "5.1 A")], [("R3", "5.1 A")])
    d.parts[0]["buyer_words"] = "see Section 5.1 for the scope"
    d.findings.clear()
    refresh(d)
    return d


def finding_of(d, check):
    return next(f["id"] for f in d.findings.values() if f["check"] == check)


@pytest.mark.parametrize("check", ["K5", "K6"])
def test_no_change_on_overlapping_proposed_parts_or_a_proposed_part_the_buyers_part_holds_is_refused(check):
    d = proposed_pair_draft()
    msg = refused(d, call("no_change", finding_of(d, check)))
    assert msg == (f"no_change: {finding_of(d, check)} ({check}) cannot be left as it is: proposed parts that draw on the same sections, or that "
                   "the buyer's parts already hold, are not kept apart. Merge the parts (merge_parts), move the items into the buyer's part "
                   "(move_items, or remove_part with items_to), or, when the buyer's documents truly do not settle it, ask_customer")
    assert d.findings[finding_of(d, check)]["state"] == "open"


def test_no_change_on_two_proposed_parts_that_look_the_same_is_refused_but_not_between_a_proposed_and_a_buyers_part():
    d = proposed_pair_draft()
    for parts, ok in ((["S5", "S6"], False), (["S1", "S5"], True)):
        d.findings["M1-x"] = {"id": "M1-x", "check": "M1", "parts": parts, "labels": [], "evidence": "", "what": "same", "state": "open"}
        if ok:
            assert applied(d, call("no_change", "M1-x")).startswith("Left M1-x")
        else:
            assert "cannot be left as it is" in refused(d, call("no_change", "M1-x"))


def test_k5_and_m1_are_settled_by_merging_and_k6_by_moving_the_items():
    d = proposed_pair_draft()
    assert "Merged" in applied(d, call("merge_parts", finding_of(d, "K5"), keep="S5", drop="S6"))
    refresh(d)
    assert d.findings[finding_of(d, "K5")]["state"] == "fixed"
    assert "R2" not in d.at("S6") and "R3" in d.at("S5")


def test_no_change_is_allowed_when_the_customer_answered_or_is_asked_about_a_finding_that_shares_a_part():
    d = proposed_pair_draft()
    d.findings[finding_of(d, "K5")]["answer"] = "keep them apart"
    assert applied(d, call("no_change", finding_of(d, "K5"))).startswith("Left K5")
    e = proposed_pair_draft()
    e.findings["M1-x"] = {"id": "M1-x", "check": "M1", "parts": ["S5", "S6"], "labels": [], "evidence": "", "what": "same", "state": "asked"}
    e.questions.append({"finding": "M1-x", "options": []})
    assert applied(e, call("no_change", finding_of(e, "K5"))).startswith("Left K5")


# ---- rename_part (owner decision 2026-12-10: a buyer's part may be renamed, the buyer's title is kept)
def test_renaming_a_buyers_part_works_and_keeps_the_buyers_title_set_once():
    d = refreshed()
    k = ids(d)["K1"]
    assert applied(d, call("rename_part", k, part="S1", title=" Our technical  approach ")) == (
        "Renamed S1 from 'Technical response' to 'Our technical approach' (the buyer's title: 'Technical response')")
    assert (d.part("S1")["title"], d.part("S1")["buyer_title"]) == ("Our technical approach", "Technical response")
    applied(d, call("rename_part", k, part="S1", title="Approach"))
    assert (d.part("S1")["title"], d.part("S1")["buyer_title"]) == ("Approach", "Technical response")  # the first buyer title stays
    assert d.buyer_name(d.part("S1")) == "Technical response" and d.buyer_name(d.part("S3")) == "Pricing"
    assert d.changes[-1]["tool"] == "rename_part" and d.keys() == ["S1", "S2", "S3", "S4"]


def test_renaming_a_proposed_part_keeps_no_buyer_title_and_the_refusals():
    d = refreshed()
    k = ids(d)["K1"]
    applied(d, call("rename_part", k, part="S2", title="Added value"))
    assert d.part("S2")["title"] == "Added value" and "buyer_title" not in d.part("S2")
    assert refused(d, call("rename_part", k, part="S9", title="x")) == "rename_part: part 'S9' is not a part. Parts now: S1, S2, S3, S4"
    assert refused(d, call("rename_part", k, part="S1", title=" ")) == "rename_part: title must be a non-empty text"
    assert refused(d, call("rename_part", k, part="S1", title="pricing")) == (
        "rename_part: a part titled 'pricing' already exists. Use another title, or settle the finding another way")
    assert refused(d, call("rename_part", k, part="S1", title="Technical response")) == (
        "rename_part: S1 (Technical response) already has the title 'Technical response'; nothing was changed")


def test_the_buyers_wording_is_read_from_the_buyer_title_after_a_rename():
    from fact_extractor.outline.findings import has_parts_named

    d = refreshed()
    form = next(p for p in d.parts if p["kind"] == "form")
    form["title"] = "Attachment B pricing sheet"
    assert has_parts_named(d, {"what": "Attachment B is not a part", "reason": ""})
    applied(d, call("rename_part", ids(d)["K1"], part=form["key"], title="Our price sheet"))
    assert has_parts_named(d, {"what": "Attachment B is not a part", "reason": ""})  # the buyer's title still answers to the buyer's name
