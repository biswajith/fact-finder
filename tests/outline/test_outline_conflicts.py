"""Open conflicts linked to the items of a stored outline, at display time. No model is called."""

from __future__ import annotations

from fact_extractor.outline.conflicts import conflict_links, conflict_section

GROUPS = [{"key": "V1", "title": "Volume 1", "parts": ["S1", "S2"]}]

OLD = {  # version 1: parts list every item placed there; items carry places only
    "parts": [{"key": "S1", "title": "Approach", "items": ["R1", "R2"]},
              {"key": "S2", "title": "Pricing", "items": ["R2", "G1"]}],
    "groups": GROUPS,
    "items": [{"label": "R1", "fact_ids": ["f_a"], "places": ["S1"]},
              {"label": "R2", "fact_ids": ["f_b", "f_c"], "places": ["S2", "S1"]},
              {"label": "G1", "fact_ids": ["f_d"], "places": ["V1"]},
              {"label": "R3", "fact_ids": ["f_e"], "places": [], "status": "sending"}],
}

NEW = {  # version 2: parts name their main items and mentions; groups and whole come from places
    "version": 2,
    "parts": [{"key": "S1", "title": "Approach", "items": ["R1"], "also": ["R2"], "criteria": ["C1"]},
              {"key": "S2", "title": "Pricing", "items": ["R2"], "also": [], "criteria": []}],
    "groups": GROUPS,
    "items": [{"label": "R1", "fact_ids": ["f_a"], "places": ["S1"], "main": "S1"},
              {"label": "R2", "fact_ids": ["f_b"], "places": ["S1", "S2"], "main": "S2"},
              {"label": "R4", "fact_ids": ["f_w"], "places": ["whole"], "main": "whole"},
              {"label": "C1", "fact_ids": ["f_c"], "places": ["S1"], "main": ""}],
}


def conflict(cid, fact_ids, status="open", title="Dates differ"):
    return {"id": cid, "title": title, "description": "the RFP says 9 May; the call said 12 May",
            "fact_ids": fact_ids, "status": status, "resolution": None}


def test_only_open_conflicts_are_linked():
    links = conflict_links(OLD, [conflict("d:1", ["f_a"], status="resolved"), conflict("d:2", ["f_d"])], set())
    assert links == [{"conflict_id": "d:2", "title": "Dates differ", "internal": False, "labels": ["G1"],
                      "parts": ["V1"]}]


def test_a_conflict_that_is_settled_drops_its_link_and_its_section():
    open_one = conflict("d:1", ["f_a", "f_z"])
    assert conflict_links(OLD, [open_one], set())[0]["labels"] == ["R1"]
    settled = {**open_one, "status": "resolved", "resolution": {"option": 0}}
    assert conflict_links(OLD, [settled], set()) == [] and conflict_section(conflict_links(OLD, [settled], set())) == ""


def test_labels_are_found_through_fact_ids_in_item_order():
    links = conflict_links(OLD, [conflict("d:1", ["f_c", "f_a", "f_nowhere"]), conflict("d:2", ["f_nowhere"])], set())
    assert [(lk["conflict_id"], lk["labels"]) for lk in links] == [("d:1", ["R1", "R2"])]


def test_an_old_record_takes_its_parts_from_places_in_part_order():
    links = conflict_links(OLD, [conflict("d:1", ["f_b"]), conflict("d:2", ["f_e"])], set())
    assert [lk["parts"] for lk in links] == [["S1", "S2"], []]
    assert conflict_section(links).splitlines()[-1] == "- R3: in an open conflict: Dates differ (d:2)"


def test_a_new_record_takes_its_parts_from_items_also_and_criteria_plus_whole_from_places():
    stale = {**NEW, "items": [{**NEW["items"][1], "places": ["S9"]}, *NEW["items"][2:]]}  # S keys come from parts
    links = conflict_links(stale, [conflict("d:1", ["f_b", "f_w"]), conflict("d:2", ["f_c"])], set())
    assert [(lk["labels"], lk["parts"]) for lk in links] == [(["R2", "R4"], ["S1", "S2", "whole"]), (["C1"], ["S1"])]


def test_the_places_of_several_items_are_in_part_order_then_groups_then_whole():
    record = {**OLD, "items": [{"label": "R7", "fact_ids": ["f_x"], "places": ["whole"]},
                               {"label": "R8", "fact_ids": ["f_x"], "places": ["S2"]},
                               {"label": "G2", "fact_ids": ["f_x"], "places": ["V1"]},
                               {"label": "R9", "fact_ids": ["f_x"], "places": ["S1"]}]}
    assert conflict_links(record, [conflict("d:1", ["f_x"])], set())[0]["parts"] == ["S1", "S2", "V1", "whole"]


def test_an_item_in_two_conflicts_is_linked_to_each():
    links = conflict_links(NEW, [conflict("d:1", ["f_a"], title="One"), conflict("d:2", ["f_a", "f_b"], title="Two")],
                           set())
    assert [(lk["conflict_id"], lk["labels"]) for lk in links] == [("d:1", ["R1"]), ("d:2", ["R1", "R2"])]


def test_an_internal_conflict_shows_no_title_or_wording_in_the_section():
    links = conflict_links(NEW, [conflict("d:1", ["f_a", "f_call"], title="RFP disagrees with Call 3 May: Sam said"),
                                 conflict("d:2", ["f_b"], title="Two prices")], {"f_call"})
    assert [lk["internal"] for lk in links] == [True, False]
    section = conflict_section(links)
    assert section == ("\n## Open conflicts\n\n"
                       "- R1 (S1): in an open conflict (d:1)\n"
                       "- R2 (S1, S2): in an open conflict: Two prices (d:2)\n")
    assert "Call" not in section and "Sam" not in section and "12 May" not in section


def test_no_conflicts_means_no_section():
    assert conflict_links(NEW, [], set()) == [] and conflict_section([]) == ""
