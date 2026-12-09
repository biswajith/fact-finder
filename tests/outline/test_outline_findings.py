"""The findings: the four code checks and the fifth, the model's findings kept while they hold, and how a finding is settled."""

from __future__ import annotations

import pytest
from draftkit import draft, part, placed, refreshed

from fact_extractor.outline.findings import (add_model_findings, code_findings, model_valid, open_findings, refresh, returned_findings)


def by_check(d, check):
    return [f for f in code_findings(d) if f["check"] == check]


def test_k1_a_proposed_part_between_the_buyers_parts_and_k2_a_proposed_part_with_no_item():
    d = draft()
    k1, k2 = by_check(d, "K1")[0], by_check(d, "K2")[0]
    assert k1["parts"] == ["S2", "S1", "S3"] and k1["id"].startswith("K1-")
    assert k1["what"] == "S2 (Extras) is a proposed part but sits between the buyer's parts S1 (Technical response) and S3 (Pricing)"
    assert k2["parts"] == ["S2"] and k2["what"] == "S2 (Extras) is a proposed part with no item placed at it"


def test_k1_and_k2_are_settled_when_the_part_moves_to_the_end_or_gets_an_item():
    d = draft()
    d.parts.append(d.parts.pop(1))
    d.placements["R1"]["places"].append("S2")
    assert by_check(d, "K1") == [] and by_check(d, "K2") == []


def test_k3_the_buyers_words_point_to_a_section_that_is_answered_elsewhere():
    d = draft()
    (k3,) = by_check(d, "K3")
    assert k3["parts"] == ["S3"] and k3["labels"] == ["R5", "R6"] and k3["evidence"] == "Section 4"
    assert k3["what"] == ("the buyer's words for S3 (Pricing) point to Section 4, but 2 item(s) from that section sit elsewhere "
                          "(S1 (Technical response): 2, S4 (Certification form): 1)")


def test_k3_is_settled_by_a_place_at_the_part_and_ignores_items_the_repair_moved():
    d = draft()
    d.placements["R5"]["places"].append("S3")
    d.placements["R6"]["places"].append("S3")
    assert by_check(d, "K3") == []
    d2 = draft()
    d2.moved.update({"R5", "R6"})
    assert by_check(d2, "K3") == []


def test_k3_does_not_list_evaluation_statements_which_the_item_tools_do_not_move():
    d = draft(placements={**draft().placements, "C1": placed("S1", main="")},
              items_info={**draft().items_info, "C1": {"heading": "4.1 Scoring", "text": "c", "kind": "criterion"}})
    (k3,) = by_check(d, "K3")
    assert k3["labels"] == ["R5", "R6"]


def test_k4_a_thing_to_send_back_that_no_part_covers_and_what_covers_it():
    send = {"ref": "T9", "what": "the price table", "decision": "send back", "as": "table", "part": "", "reason": "Fill it in."}
    d = draft(attachments=[send, {**send, "ref": "T1", "decision": "read only"}, "junk"])
    (k4,) = by_check(d, "K4")
    assert k4["what"] == "the buyer wants T9 (the price table) sent back, but no part or returned file covers it"
    assert k4["parts"] == [] and k4["evidence"] == "Fill it in."
    assert by_check(draft(attachments=[{**send, "part": "S3"}]), "K4") == []  # a part
    d2 = draft(attachments=[{**send, "part": "S99"}])
    d2.gone["S99"] = "S3"
    assert by_check(d2, "K4") == []  # a part it was merged into
    assert by_check(draft(attachments=[{**send, "what": "the Price sheet.xlsx table"}]), "K4") == []  # a returned file of that name


CALDERA_ENTRY = {"ref": "3", "what": "CS-2026-014 Attachments A-B fill-in template containing Attachment A and Attachment B",
                 "decision": "send back", "as": "form", "part": "",
                 "reason": "Complete the Attachment A and Attachment B workbooks in the provided template; submit them as separate files."}


def caldera_parts(kind_b="form"):
    return [part("S10", "Attachment B Price Proposal Form", kind_b, False, ["P10"]), part("S12", "Attachment A Requirements Compliance Matrix", "form", False, ["P12"])]


def test_k4_does_not_fire_when_every_attachment_the_entry_names_is_a_part_of_that_name():
    d = draft(parts=caldera_parts(), returned_as=[], placements={}, items_info={}, attachments=[CALDERA_ENTRY])
    assert by_check(d, "K4") == []


@pytest.mark.parametrize("parts, entry", [
    ([caldera_parts()[0]], CALDERA_ENTRY),  # Attachment A is not a part
    (caldera_parts(kind_b="section"), CALDERA_ENTRY),  # a section is not something returned
    ([part("S10", "Price for Attachment B", "form", False, ["P10"]), caldera_parts()[1]], CALDERA_ENTRY),  # the title does not start with it
    ([part("S10", "Attachment BB Form", "form", False, ["P10"]), caldera_parts()[1]], CALDERA_ENTRY),  # BB is not B
    (caldera_parts(), {**CALDERA_ENTRY, "what": "the fill-in template", "reason": "Complete the workbooks."}),  # it names no attachment
])
def test_k4_still_fires_when_the_names_are_not_all_covered_exactly(parts, entry):
    d = draft(parts=parts, returned_as=[], placements={}, items_info={}, attachments=[entry])
    assert len(by_check(d, "K4")) == 1
    assert returned_findings(d)[0]["id"] == by_check(d, "K4")[0]["id"]


def proposed_pair(items_a, items_b, kind="requirement"):
    """Two proposed parts S5 and S6; items_x is a list of (label, heading) placed at it."""
    parts = [part("S1", "Technical response", "section", False, ["P1"]), part("S5", "Support tiers", "section", True, []),
             part("S6", "Supporting papers", "section", True, [])]
    placements = {"R1": {"places": ["S1"], "status": "", "reason": ""}}
    info = {"R1": {"heading": "1 Intro", "text": "t", "kind": "requirement"}}
    for key, group in (("S5", items_a), ("S6", items_b)):
        for lab, heading in group:
            placements.setdefault(lab, {"places": [], "status": "", "reason": ""})["places"].append(key)
            info[lab] = {"heading": heading, "text": "t", "kind": kind if lab.startswith("R") else "criterion"}
    for lab, e in placements.items():
        e["main"] = "" if info[lab]["kind"] == "criterion" else e["places"][0]
    return draft(parts=parts, returned_as=[], placements=placements, items_info=info)


def test_k5_two_proposed_parts_that_draw_on_the_same_sections():
    d = proposed_pair([("R2", "5.1 Support"), ("R3", "7.1 Pricing")], [("R4", "5.1 Support"), ("R5", "7.1 Pricing; 9 Other")])
    (k5,) = by_check(d, "K5")
    assert k5["parts"] == ["S5", "S6"] and k5["id"].startswith("K5-") and k5["labels"] == []
    assert k5["evidence"] == "5.1 Support; 7.1 Pricing"
    assert k5["what"] == ("S5 (Support tiers) and S6 (Supporting papers) are both proposed and draw on the same sections of the "
                          "buyer's documents: merge them, or move the items into the buyer's part")


def test_k5_needs_one_side_to_have_every_heading_in_the_other_and_both_to_hold_items_with_headings():
    assert by_check(proposed_pair([("R2", "5.1 A")], [("R3", "5.1 A"), ("R4", "6 B")]), "K5")  # one inside the other, either way round
    assert by_check(proposed_pair([("R2", "5.1 A"), ("R3", "7 C")], [("R4", "5.1 A"), ("R5", "6 B")]), "K5") == []  # they only overlap
    assert by_check(proposed_pair([("R2", "5.1 A")], []), "K5") == []  # one holds no item
    assert by_check(proposed_pair([("R2", "")], [("R3", "")]), "K5") == []  # no heading is known: nothing is shared
    assert by_check(proposed_pair([("C1", "5.1 A")], [("C2", "5.1 A")]), "K5") == []  # criteria are not items here


def test_k5_does_not_merge_away_proposed_appendices_that_draw_on_the_same_heading():
    d = proposed_pair([("R2", "Appendices")], [("R3", "Appendices")])
    assert by_check(d, "K5")
    for kinds in (("attachment", "form"), ("table", "attachment")):
        for p, kind in zip(d.parts[1:], kinds):
            p["kind"] = kind
        assert by_check(d, "K5") == []
    d.parts[1]["kind"] = "section"  # a proposed section is compared only with another proposed section
    assert by_check(d, "K5") == []


def test_k5_does_not_compare_a_proposed_part_with_a_buyers_part():
    d = proposed_pair([("R2", "1 Intro")], [])
    assert by_check(d, "K5") == []


def test_k5_is_settled_by_merging_the_parts():
    from draftkit import call, applied, ids
    d = proposed_pair([("R2", "5.1 A")], [("R3", "5.1 A")])
    refresh(d)
    k5 = ids(d)["K5"]
    assert "Merged" in applied(d, call("merge_parts", k5, keep="S5", drop="S6"))
    refresh(d)
    assert d.findings[k5]["state"] == "fixed"


def test_refresh_fixes_what_went_away_and_reopens_what_comes_out_again():
    d = refreshed()
    assert {f["check"] for f in open_findings(d)} == {"K1", "K2", "K3"}
    k2 = next(f for f in d.findings.values() if f["check"] == "K2")
    d.placements["R1"]["places"].append("S2")
    refresh(d)
    assert k2["state"] == "fixed" and {f["check"] for f in open_findings(d)} == {"K1", "K3"}
    d.placements["R1"]["places"].remove("S2")
    refresh(d)
    assert k2["state"] == "open"


def test_a_finding_that_was_asked_or_left_is_not_touched_by_refresh():
    d = refreshed()
    k2 = next(f for f in d.findings.values() if f["check"] == "K2")
    k2["state"] = "left"
    d.placements["R1"]["places"].append("S2")
    d.placements["R1"]["places"].remove("S2")
    refresh(d)
    assert k2["state"] == "left"


def test_an_open_finding_takes_the_new_wording_when_the_draft_changes():
    d = refreshed()
    k3 = next(f for f in d.findings.values() if f["check"] == "K3")
    d.placements["R5"]["places"].append("S3")
    refresh(d)
    assert k3["labels"] == ["R6"] and k3["what"].startswith("the buyer's words for S3 (Pricing) point to Section 4, but 1 item(s)")


def m(check, parts, labels):
    return {"id": f"{check}-x", "check": check, "parts": parts, "labels": labels, "evidence": "e", "what": "w"}


def test_the_model_findings_hold_while_the_parts_and_places_they_name_are_there():
    d = draft()
    assert model_valid(d, m("M1", ["S1", "S3"], [])) and not model_valid(d, m("M1", ["S1", "S9"], []))
    assert model_valid(d, m("M2", ["S4", "S3"], [])) and not model_valid(d, m("M2", ["S9", "S3"], [])) and not model_valid(d, m("M2", ["S4", "S9"], []))
    assert not model_valid(d, m("M7", [], []))
    add = m("M3", ["S1", "S3"], ["R1", "R6", "R404"])  # R6 sits at S1 and S4: still to add at S3
    d.placements["R6"]["places"].append("S3")
    assert model_valid(d, add) and add["labels"] == ["R1"]  # R6 is at S3 now: dropped from the finding
    d.placements["R1"]["places"].append("S3")
    assert not model_valid(d, add)
    d.placements["R2"]["places"] = ["whole"]
    assert not model_valid(d, m("M3", ["S1", "S3"], ["R2"]))


def test_m4_needs_another_place_or_a_part_to_go_to():
    d = draft()
    to_s3 = m("M4", ["S1", "S3"], ["R1", "R6"])
    assert model_valid(d, to_s3) and to_s3["labels"] == ["R1", "R6"]
    no_to = m("M4", ["S1"], ["R1", "R6"])
    assert model_valid(d, no_to) and no_to["labels"] == ["R6"]  # R1 has no other place
    assert not model_valid(d, m("M4", ["S1", "S9"], ["R1"])) and not model_valid(d, m("M4", ["S9"], ["R6"]))


def test_model_findings_are_added_once_and_kept_in_the_order_given():
    d = draft()
    add_model_findings(d, [m("M1", ["S1", "S3"], []), m("M2", ["S4", "S3"], [])])
    add_model_findings(d, [m("M1", ["S1", "S3"], [])])
    assert d.model_ids == ["M1-x", "M2-x"] and d.findings["M1-x"]["state"] == "open" and len(d.findings) == 2
    d.parts.pop(0)  # S1 is gone: the M1 no longer holds
    refresh(d)
    assert d.findings["M1-x"]["state"] == "fixed" and d.findings["M2-x"]["state"] == "open"


def test_refresh_never_fixes_or_reopens_an_instruction_of_the_customer():
    d = refreshed()
    d.findings["I1"] = {"id": "I1", "check": "I", "parts": [], "labels": [], "evidence": "", "what": "w", "state": "open", "customer": True}
    refresh(d)
    assert d.findings["I1"]["state"] == "open"
    d.findings["I1"]["state"] = "fixed"
    refresh(d)
    assert d.findings["I1"]["state"] == "fixed"


def prescribed_pointing(purpose="", words="", kind="form", **over):
    """A buyer's part S1 pointing to a section (by its words or the purpose of its form), and a proposed part S5 holding the items given."""
    parts = [part("S1", "Requirements form", kind, False, ["P1"], words), part("S5", "Functional topics", "section", True, [])]
    parts[0]["purpose"] = purpose
    return parts


def proposed_holding(items, parts, returned=()):
    d = proposed_pair(items, [])
    return draft(parts=parts, returned_as=list(returned), placements=d.placements, items_info=d.items_info)


def test_k6_a_proposed_part_whose_items_all_come_from_a_section_a_buyers_part_points_to():
    parts = prescribed_pointing(words="Complete the template for Section 4 and return it")
    d = proposed_holding([("R2", "4.2 Scope"), ("R3", "4.3 Method")], [parts[0], {**parts[1], "key": "S5"}])
    (k6,) = by_check(d, "K6")
    assert k6["parts"] == ["S5", "S1"] and k6["id"].startswith("K6-") and k6["evidence"] == "Section 4"
    assert k6["what"] == ("every item of S5 (Functional topics), a proposed part, comes from sections the buyer's words point to "
                          "(Section 4: S1 (Requirements form)): the items belong in the buyer's part, not in a part of its own")


def test_k6_also_reads_the_purpose_of_a_form_and_of_a_returned_file():
    by_purpose = prescribed_pointing(purpose="Records the answers to Section 4 requirements")
    assert by_check(proposed_holding([("R2", "4.2 Scope")], by_purpose), "K6")
    returned = [{"label": "P2", "name": "Template", "parts": ["S1"], "why": "w", "purpose": "Answers the requirements of Section 4"}]
    assert by_check(proposed_holding([("R2", "4.2 Scope")], prescribed_pointing(), returned), "K6")


def test_k6_is_not_raised_when_a_source_is_outside_the_pointed_sections_or_unknown_or_the_part_is_not_proposed():
    parts = prescribed_pointing(words="Section 4")
    assert by_check(proposed_holding([("R2", "4.2 Scope"), ("R3", "7 Other")], parts), "K6") == []  # one item from elsewhere
    assert by_check(proposed_holding([("R2", "")], parts), "K6") == []  # no known heading
    assert by_check(proposed_holding([("R2", "4.2 Scope")], prescribed_pointing()), "K6") == []  # nothing points to a section
    assert by_check(proposed_holding([("R2", "44 Scope")], parts), "K6") == []  # Section 44 is not Section 4
    buyers = [parts[0], {**parts[1], "proposed": False}]
    assert by_check(proposed_holding([("R2", "4.2 Scope")], buyers), "K6") == []
    assert by_check(proposed_holding([("C1", "4.2 Scope")], parts), "K6") == []  # evaluation statements are not items here
    assert by_check(draft(), "K6") == []


def test_k6_is_settled_by_moving_the_items_into_the_buyers_part():
    from draftkit import applied, call, ids
    d = proposed_holding([("R2", "4.2 Scope")], prescribed_pointing(words="Section 4"))
    refresh(d)
    k6 = ids(d)["K6"]
    applied(d, call("remove_part", k6, part="S5", items_to="S1"))
    refresh(d)
    assert d.findings[k6]["state"] == "fixed"
