"""The tools: each one applied once, and every refusal message at least once, as the repair agent sees them."""

from __future__ import annotations

import json

import pytest
from draftkit import PRICE_SHEET, applied, call, draft, ids, refreshed, refused

from fact_extractor.outline import OutlineError
from fact_extractor.outline.draft import TOOL_FIELDS
from fact_extractor.outline.edits import TOOLS, apply
from fact_extractor.outline.findings import refresh

GOOD = "Pricing is set out in Section 4"
ALL_TOOLS = ("merge_parts", "move_part", "move_items", "add_place", "remove_place", "set_returned_as", "add_part", "remove_part",
             "ask_customer", "no_change", "read_section")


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


def test_merging_two_parts_moves_the_criteria_of_the_dropped_part_with_its_items():
    d = refreshed(placements={**draft().placements, "C1": {"places": ["S3"], "status": "", "reason": ""}},
                  items_info={**draft().items_info, "C1": {"heading": "", "text": "c", "kind": "criterion"}})
    d.part("S3")["criteria"].append("C1")
    applied(d, call("merge_parts", ids(d)["K1"], keep="S1", drop="S3"))
    assert d.part("S1")["criteria"] == ["C1"] and d.placements["C1"]["places"] == ["S1"]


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
    d.placements["R3"]["places"] = ["S2"]
    d.placements["R4"]["places"] = ["S2", "S1"]
    assert refused(d, call("remove_part", k2, part="S2")) == (
        'remove_part: 2 item(s) are placed at S2 (Extras) (R3, R4). Send items_to: another part key or "whole"')
    assert refused(d, call("remove_part", k2, part="S2", items_to="S2")) == (
        'remove_part: items_to \'S2\' must be another existing part key or "whole". Parts now: S1, S3, S4')
    assert refused(d, call("remove_part", k2, part="S2", items_to="whole")) == (
        'remove_part: "whole" stands alone, but R4 also sit(s) at another place. Send items_to as a part key')
    assert applied(d, call("remove_part", k2, part="S2", items_to="S3")) == "Removed the proposed part S2; 2 item(s) moved to S3"
    assert d.placements["R3"]["places"] == ["S3"] and d.placements["R4"]["places"] == ["S3", "S1"] and d.gone == {"S2": "S3"}


def test_remove_part_to_whole_and_the_refusals_about_the_buyers_items_and_files():
    d = refreshed()
    k2 = ids(d)["K2"]
    d.placements["R3"]["places"] = ["S2"]
    assert applied(d, call("remove_part", k2, part="S2", items_to="whole")).endswith("1 item(s) moved to whole")
    assert d.placements["R3"]["places"] == ["whole"] and d.gone == {}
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
    assert applied(d, fields()) == "S4 is no longer a part: it is the file 'Cert.docx' that answers S3; 1 item(s) now at S3"
    assert d.keys() == ["S1", "S2", "S3"] and d.placements["R6"]["places"] == ["S1", "S3"] and d.gone == {"S4": "S3"}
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
def test_add_place_places_items_one_more_time_and_refuses_what_cannot_be_added():
    d = refreshed(groups=[{"key": "V1", "title": "Volume 1", "parts": ["S3", "S4"]}])
    k = ids(d)["K3"]
    d.placements["R3"] = {"places": [], "status": "left out", "reason": "x"}
    d.placements["R7"] = {"places": ["whole"], "status": "", "reason": ""}
    assert refused(d, call("add_place", k, labels=[], to="S2")) == 'add_place: labels must be a non-empty list of item labels, for example ["R12", "R13"]'
    assert refused(d, call("add_place", k, labels=["R1", "R1"], to="S2")) == "add_place: a label is repeated in labels (R1). Name each item once"
    assert refused(d, call("add_place", k, labels=["R1"], to="S99")) == (
        'add_place: to \'S99\' is not a part, a group or "whole". Choose one of: S1, S2, S3, S4, V1, whole')
    assert refused(d, call("add_place", k, labels=["R99"], to="S2")) == "add_place: R99 is not an item that is placed anywhere. Use item labels from the findings"
    assert refused(d, call("add_place", k, labels=["R3"], to="S2")) == (
        "add_place: R3 sit(s) nowhere now, so there is no place to add to. Settle the finding another way, or ask the customer")
    assert refused(d, call("add_place", k, labels=["R1", "R6"], to="S4")) == (
        "add_place: R6 already sit(s) at S4 (Certification form); nothing was applied. Send only items that do not sit there")
    assert refused(d, call("add_place", k, labels=["R1"], to="whole")) == (
        'add_place: "whole" stands alone, but R1 already sit(s) at another place. Send to as a part key')
    assert refused(d, call("add_place", k, labels=["R7"], to="S2")) == (
        'add_place: R7 sit(s) at "whole", which stands alone, so no part can be added. Settle the finding another way')
    assert refused(d, call("add_place", k, labels=["R1"])).startswith("add_place: missing to. Send {")
    assert applied(d, call("add_place", k, labels=["R1", "R5"], to="S3")) == "Also placed 2 items (R1, R5) at S3 (Pricing)"
    assert applied(d, call("add_place", k, labels=["R1"], to="V1")) == "Also placed 1 item (R1) at V1"
    assert d.placements["R1"]["places"] == ["S1", "S3", "V1"] and d.n_added == 3
    refresh(d)
    assert d.findings[k]["labels"] == ["R6"]  # R5 now sits at S3; R6 still does not


def test_a_criterion_placed_with_add_place_also_joins_the_criteria_of_the_part():
    d = refreshed(placements={**draft().placements, "C1": {"places": ["S1"], "status": "", "reason": ""}},
                  items_info={**draft().items_info, "C1": {"heading": "", "text": "c", "kind": "requirement"}})
    d.part("S1")["criteria"].append("C1")
    applied(d, call("add_place", ids(d)["K3"], labels=["C1"], to="S3"))
    assert d.part("S3")["criteria"] == ["C1"] and d.part("S1")["criteria"] == ["C1"]
    applied(d, call("remove_place", ids(d)["K3"], labels=["C1"], buyer_words=GOOD, **{"from": "S1"}))
    assert d.part("S1")["criteria"] == []


def test_remove_place_takes_an_item_out_of_one_part_when_the_buyers_words_show_it():
    d = refreshed()
    k = ids(d)["K3"]
    d.placements["R2"]["places"] = ["S1", "S2"]
    far = "Pricing is set out in Section 4 and the price sheet must be completed. Hello"
    assert refused(d, call("remove_place", k, labels=["R2"], buyer_words=GOOD, **{"from": "S9"})) == (
        'remove_place: from \'S9\' is not a part, a group or "whole". Choose one of: S1, S2, S3, S4, whole')
    assert refused(d, call("remove_place", k, labels=["R404"], buyer_words=GOOD, **{"from": "S1"})).startswith("remove_place: R404 is not an item")
    assert refused(d, call("remove_place", k, labels=["R1"], buyer_words=GOOD, **{"from": "S1"})) == (
        "remove_place: R1 has no other place: use move_items, or ask the customer")
    assert refused(d, call("remove_place", k, labels=["R2", "R3"], buyer_words=GOOD, **{"from": "S1"})) == (
        "remove_place: R3 has no other place: use move_items, or ask the customer")
    assert refused(d, call("remove_place", k, labels=["R2"], buyer_words=GOOD, **{"from": "S3"})) == (
        "remove_place: not placed at S3: R2 is at S1, S2. Send from as a place the item is at now")
    assert refused(d, call("remove_place", k, labels=["R2"], **{"from": "S1"})) == (
        "remove_place: taking an item out of a part needs the buyer's words that show it does not belong there, copied exactly "
        '("buyer_words"). When the documents do not settle it, ask the customer, or leave the item where it is')
    assert refused(d, call("remove_place", k, labels=["R2"], buyer_words="Section 4", **{"from": "S1"})).endswith("(at least 12 characters)")
    assert refused(d, call("remove_place", k, labels=["R2"], buyer_words=far, **{"from": "S1"})).startswith('remove_place: buyer_words "Pricing is set out')
    quote = 'PRICING is set out in Section 4 and the price "sheet" - Tab 2 - must be completed'
    assert applied(d, call("remove_place", k, labels=["R2"], buyer_words=quote, **{"from": "S1"})) == (
        f'Took 1 item (R2) out of S1 (Technical response) (the buyer\'s words: "{quote}")')
    assert d.placements["R2"]["places"] == ["S2"] and d.n_removed == 1 and "R2" in d.moved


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
    assert d.placements["R5"]["places"] == ["S4"] and d.n_moved == 1 and "R5" in d.moved
    assert applied(d, mv(labels=["R1"], to="whole", **{"from": "S1"})).startswith("Moved 1 item(s) (R1) from S1")
    assert d.placements["R1"]["places"] == ["whole"]


def test_move_items_lists_six_labels_and_then_dots():
    d = refreshed(placements={f"R{i}": {"places": ["S1"], "status": "", "reason": ""} for i in range(1, 9)},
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
    d = refreshed(placements={**draft().placements, "C1": {"places": ["S1", "S3"], "status": "", "reason": ""}},
                  items_info={**draft().items_info, "C1": {"heading": "", "text": "c", "kind": "criterion"}})
    msg = refused(d, call(tool, ids(d)["K3"], **fields))
    assert msg == (f"{tool}: C1 is a scoring criterion; criteria are decided for a whole part and are not moved as items. "
                   "Settle the finding another way.")
    assert d.placements["C1"]["places"] == ["S1", "S3"]


def test_a_criterion_among_other_items_refuses_the_whole_call_and_nothing_is_applied():
    d = refreshed(placements={**draft().placements, "C1": {"places": ["S1"], "status": "", "reason": ""}},
                  items_info={**draft().items_info, "C1": {"heading": "", "text": "c", "kind": "criterion"}})
    assert "C1 is a scoring criterion" in refused(d, call("add_place", ids(d)["K3"], labels=["R1", "C1"], to="S3"))
    assert d.placements["R1"]["places"] == ["S1"]


# ---- ask_customer
def test_ask_customer_records_one_question_with_a_card_of_parts():
    d = refreshed()
    k = ids(d)["K3"]

    def ask(**kw):
        return call("ask_customer", k, **{"kind": "part", "question": "Which part answers it?", "options": ["S1", "S3"], **kw})

    assert refused(d, ask(kind="value")) == 'ask_customer: kind must be "part" (the options are keys of parts of the outline); got \'value\''
    assert refused(d, ask(options="S1")) == "ask_customer: options must be a list of part keys"
    assert refused(d, ask(options=["S1"])) == "ask_customer: options: give 2 to 12 part keys to choose between, not 1; with one option, there is nothing to ask: go on with it"
    assert refused(d, ask(options=[])) == "ask_customer: options: give 2 to 12 part keys to choose between, not 0; with none, there is nothing to ask"
    assert refused(d, ask(options=["S1"] * 13)) == "ask_customer: options: give 2 to 12 part keys to choose between, not 13; keep the 12 most likely"
    assert refused(d, ask(options=["S1", "S1", "S3"])) == "ask_customer: options: S1 given twice; every option must be different"
    assert refused(d, ask(options=["S1", "S99"])) == "ask_customer: options: no part 'S99'; use part keys of the outline (S1, S2, S3, S4)"
    assert refused(d, ask(question=" Which part answers it?")) == "ask_customer: question: must be text with no space at the start or end; send the question alone"
    assert refused(d, ask(question="Which?")) == "ask_customer: question: it is 6 characters; give 10 to 200, one short question"
    assert refused(d, ask(question="Which part answers it")) == (
        'ask_customer: question: must end with "?"; ask one question the buttons answer, for example "Which part answers this?"')
    assert refused(d, ask(question="Which [[part]] answers it?")) == "ask_customer: question: must not contain a [[ marker; write plain words, the card shows the options"
    named = ("ask_customer: question: must not name the option {}; the card shows every option, so ask without listing them, "
             'for example "Which part answers this?"')
    assert refused(d, ask(question="Does S1 answer it?")) == named.format("S1")
    assert refused(d, ask(question="Does Pricing answer it?")) == named.format("Pricing")
    assert applied(d, ask()) == "Asked the customer: Which part answers it? Options: S1, S3"
    assert d.findings[k]["state"] == "asked"
    assert d.questions == [{"question": "Which part answers it?", "kind": "part", "finding": k, "reason": "because",
                            "options": [{"key": "S1", "label": "Technical response"}, {"key": "S3", "label": f"Pricing (returned as {PRICE_SHEET})"}]}]
    json.dumps(d.questions)


def test_one_question_a_finding():
    d = refreshed()
    k = ids(d)["K3"]
    ask = call("ask_customer", k, kind="part", question="Which part answers it?", options=["S1", "S3"])
    applied(d, ask)
    d.findings[k]["state"] = "open"
    assert refused(d, ask) == f"ask_customer: finding {k} already has a question; one question per finding"


def test_a_choice_between_the_same_parts_is_asked_once_in_whatever_order():
    d = refreshed()
    i = ids(d)
    ask = call("ask_customer", i["K3"], kind="part", question="Which part answers it?", options=["S1", "S3"])
    applied(d, ask)
    other = call("ask_customer", i["K2"], kind="part", question="Which one is the file?", options=["S3", "S1"])
    assert refused(d, other) == (f"ask_customer: the customer is already asked to choose between S3, S1 (finding {i['K3']}); one question per choice. "
                                 "This finding waits on the same answer: call no_change for it with that as the reason.")
    assert applied(d, {**other, "options": ["S1", "S2"]}) == "Asked the customer: Which one is the file? Options: S1, S2"
    assert len(d.questions) == 2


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
