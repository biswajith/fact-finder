"""Steps 3 and 4: what the placing step is shown for a batch, every refusal of its answer, and the bucket an item went to."""

from __future__ import annotations

from dataclasses import replace

import pytest
from stepkit import small

from fact_extractor.outline.placing import BATCH, BUCKET_OF_STATUS, NO_PLACE, NO_PLACE_C, bucket, check_placements, place_input
from fact_extractor.outline.shaping import FormRows

PARTS = [{"key": "S1", "title": "Technical", "kind": "section", "limit": "10 pages", "buyer_words": "how it works"},
         {"key": "S2", "title": "Price", "kind": "form", "limit": "", "purpose": "the price of each service line"}]
GROUPS = [{"key": "V1", "title": "Volume 1", "parts": ["S1", "S2"]}]
ASKED = ["R1", "R2", "G1"]


def checked(rows, asked=ASKED, criteria=()):
    return check_placements({"placements": rows}, asked, part_keys=["S1", "S2"], group_keys=["V1"], criteria=criteria)


def test_the_constants_the_trial_uses():
    assert BATCH == 50 and NO_PLACE == ("left out", "no response", "sending") and NO_PLACE_C == ("not a criterion",)


def test_place_input_lists_the_parts_what_they_are_for_the_groups_and_each_item_with_what_the_matrix_says():
    batch = small().answer_items
    out = place_input(PARTS, GROUPS, batch, returned={"S2": [{"name": "Form P", "purpose": "the prices"}]})
    assert out.split("\n") == [
        "THE PARTS (key | title | kind | limit, then what it is for, what it is returned as and the buyer's words for it where given, "
        "and the rows of its form when they were given)",
        "S1 | Technical | section | limit: 10 pages | the buyer's words: how it works",
        "S2 | Price | form | limit: none | for: the price of each service line | returned as: Form P (for: the prices)",
        "", "GROUPS OF PARTS (key | title | parts in it)", "V1 | Volume 1 | S1, S2", "",
        "ITEMS (label | kind | the heading it comes from | text | compliance matrix says)",
        'R1 | requirement | under "3. Requirements" | The system must report positions every 30 seconds | Technical; the whole proposal',
        "R2 | requirement | heading not known | Data must be kept for 7 years | no place given",
        'G1 | gate | under "3. Requirements" | Bidders must hold ISO 27001 | no place given']


def test_place_input_shows_the_rows_of_a_parts_form_and_a_gate_that_is_also_a_requirement():
    g = small()
    gate = replace(g.by_label["G1"], twin="R2")
    rows = {"S2": FormRows(("T1",), ("Line | Unit price", "Support | per month"))}
    lines = place_input(PARTS, [], [gate, g.by_label["C1"]], rows=rows).split("\n")
    assert lines[2:6] == ["S2 | Price | form | limit: none | for: the price of each service line", "  rows of its form (T1, 2 rows):",
                          "    Line | Unit price", "    Support | per month"]
    assert lines[-2:] == ['G1 | gate, also requirement R2 | under "3. Requirements" | Bidders must hold ISO 27001 | no place given',
                          'C1 | criterion | under "4. Evaluation" | Technical approach (60 points) | no place given']


def test_place_input_adds_the_faults_of_the_earlier_answer_for_the_asked_again_labels():
    out = place_input(PARTS, [], small().answer_items[:1], faults={"R1": "not answered", "R2": "answered more than once"})
    assert out.split("\n")[-4:] == ["", "FAULTS IN YOUR EARLIER ANSWER (answer again for exactly the labels above, once each):",
                                    "R1: not answered", "R2: answered more than once"]
    assert "GROUPS OF PARTS" not in out and "FAULTS" not in place_input(PARTS, [], small().answer_items, faults={})


def test_a_clean_answer_gives_every_label_its_places_and_main_place_or_its_status_and_reason():
    good, faults = checked([{"label": "R1", "places": ["S1", "V1"], "main": "S1"}, {"label": "R2", "places": ["whole"], "main": "whole"},
                            {"label": "G1", "places": [], "status": "left out", "reason": " how it is sent "}])
    assert faults == {} and good == {"R1": {"places": ["S1", "V1"], "main": "S1", "status": "", "reason": ""},
                                     "R2": {"places": ["whole"], "main": "whole", "status": "", "reason": ""},
                                     "G1": {"places": [], "main": "", "status": "left out", "reason": "how it is sent"}}


def test_an_evaluation_statement_is_placed_with_no_main_place_or_is_not_a_criterion():
    good, faults = checked([{"label": "C1", "places": ["S1", "S2"]}, {"label": "C2", "places": ["whole"], "main": ""},
                            {"label": "C3", "places": [], "status": "not a criterion", "reason": " who evaluates "}],
                           asked=["C1", "C2", "C3"], criteria=["C1", "C2", "C3"])
    assert faults == {} and good == {"C1": {"places": ["S1", "S2"], "main": "", "status": "", "reason": ""},
                                     "C2": {"places": ["whole"], "main": "", "status": "", "reason": ""},
                                     "C3": {"places": [], "main": "", "status": "not a criterion", "reason": "who evaluates"}}


@pytest.mark.parametrize("answer", [None, {}, {"placements": "x"}, [], "x"])
def test_with_no_list_of_placements_every_label_has_no_answer(answer):
    good, faults = check_placements(answer, ASKED, part_keys=["S1"], group_keys=[])
    assert good == {} and faults == {lab: "no answer (the placements list is missing)" for lab in ASKED}


NO_RG = 'not "left out", "no response" or "sending"'


@pytest.mark.parametrize("row, fault", [
    ({"label": "R1", "places": "S1"}, "places is not a list of words"),
    ({"label": "R1", "places": ["S1", 2], "main": "S1"}, "places is not a list of words"),
    ({"label": "R1"}, "places is not a list of words"),
    ({"label": "R1", "places": ["S1"]}, "main is missing: give the one place in places where the item is answered in full"),
    ({"label": "R1", "places": ["S1"], "main": " "}, "main is missing: give the one place in places where the item is answered in full"),
    ({"label": "R1", "places": ["S1"], "main": ["S1"]}, "main is missing: give the one place in places where the item is answered in full"),
    ({"label": "R1", "places": ["S1", "V1"], "main": "S2"}, "main 'S2' is not one of places (S1, V1)"),
    ({"label": "R1", "places": [], "main": "S1", "status": "left out", "reason": "r"}, "main 'S1' is not one of places ()"),
    ({"label": "R1", "places": []}, f"places is empty but status is missing, {NO_RG}"),
    ({"label": "R1", "places": [], "status": "  "}, f"places is empty but status is missing, {NO_RG}"),
    ({"label": "R1", "places": [], "status": "dropped"}, f"places is empty but status is dropped, {NO_RG}"),
    ({"label": "R1", "places": [], "status": 3}, f"places is empty but status is 3, {NO_RG}"),
    ({"label": "R1", "places": [], "status": "not a criterion", "reason": "r"}, f"places is empty but status is not a criterion, {NO_RG}"),
    ({"label": "R1", "places": [], "status": "left out"}, "left out with no reason"),
    ({"label": "R1", "places": [], "status": "no response", "reason": " "}, "no response with no reason"),
    ({"label": "R1", "places": ["S1"], "main": "S1", "status": "left out"}, "a status given together with a place"),
    ({"label": "R1", "places": ["S1", "S7", "x"], "main": "S1"}, "not a part or group you were given: S7, x"),
    ({"label": "R1", "places": ["whole", "S1"], "main": "S1"}, "whole given together with another place"),
])
def test_every_refusal_of_a_placement_of_a_requirement_or_gate(row, fault):
    good, faults = checked([row, {"label": "R2", "places": ["S2"], "main": "S2"}, {"label": "G1", "places": ["S1"], "main": "S1"}])
    assert faults == {"R1": fault} and set(good) == {"R2", "G1"}


@pytest.mark.parametrize("row, fault", [
    ({"label": "C1", "places": ["S1"], "main": "S1"}, "an evaluation statement has no main place: leave main out"),
    ({"label": "C1", "places": [], "main": "S1", "status": "not a criterion", "reason": "r"},
     "an evaluation statement has no main place: leave main out"),
    ({"label": "C1", "places": []}, 'places is empty but status is missing, not "not a criterion"'),
    ({"label": "C1", "places": [], "status": "left out", "reason": "r"}, 'places is empty but status is left out, not "not a criterion"'),
    ({"label": "C1", "places": [], "status": "not a criterion"}, "not a criterion with no reason"),
    ({"label": "C1", "places": ["S1"], "status": "not a criterion"}, "a status given together with a place"),
    ({"label": "C1", "places": ["S9"]}, "not a part or group you were given: S9"),
    ({"label": "C1", "places": ["whole", "S2"]}, "whole given together with another place"),
])
def test_every_refusal_of_a_placement_of_an_evaluation_statement(row, fault):
    good, faults = checked([row, {"label": "C2", "places": ["S2"]}], asked=["C1", "C2"], criteria=["C1", "C2"])
    assert faults == {"C1": fault} and set(good) == {"C2"}


def test_a_label_answered_twice_is_refused_both_times_and_a_label_not_asked_is_noted():
    good, faults = checked([{"label": "R1", "places": ["S1"], "main": "S1"}, {"label": "R1", "places": ["S2"], "main": "S2"},
                            {"label": "R2", "places": ["S1"], "main": "S1"}, {"label": "X9", "places": ["S1"]}, {"label": None, "places": []}, "junk"])
    assert faults == {"R1": "answered more than once", "?X9": "a label that was not asked", "?None": "a label that was not asked",
                      "G1": "not answered"}
    assert set(good) == {"R2"}


def test_a_status_given_with_places_that_are_a_status_in_a_non_string_is_read_as_text():
    good, faults = checked([{"label": "R1", "places": ["S1"], "main": "S1", "status": 0}, {"label": "R2", "places": ["S1"], "main": "S1", "status": None},
                            {"label": "G1", "places": ["S1"], "main": "S1", "status": ""}])
    assert faults == {"R1": "a status given together with a place"} and set(good) == {"R2", "G1"}


def test_a_label_is_answered_in_place_or_not_answered_never_both():
    good, faults = checked([{"label": "R1", "places": ["S9"], "main": "S9"}])
    assert faults == {"R1": "not a part or group you were given: S9", "R2": "not answered", "G1": "not answered"} and good == {}


@pytest.mark.parametrize("places, status, expected", [
    ([], "left out", "left_out"), ([], "no response", "no_response"), ([], "sending", "sending"), ([], "not a criterion", "not_criteria"),
    (["whole"], "", "whole"), (["V1"], "", "group"), (["V1", "V2"], "", "group"), (["S1"], "", "in_parts"), (["S1", "V1"], "", "in_parts"),
    (["whole", "S1"], "", "in_parts")])
def test_bucket_says_where_an_item_went(places, status, expected):
    assert bucket(places, status, ["V1", "V2"]) == expected


def test_every_status_has_a_bucket():
    assert BUCKET_OF_STATUS == {"left out": "left_out", "no response": "no_response", "sending": "sending", "not a criterion": "not_criteria"}


def test_a_label_for_sending_is_accepted_with_a_reason_and_refused_without_one():
    good, faults = checked([{"label": "R1", "places": [], "status": "sending", "reason": " two files "}])
    assert good["R1"] == {"places": [], "main": "", "status": "sending", "reason": "two files"}
    assert faults == {"R2": "not answered", "G1": "not answered"}
    _, faults = checked([{"label": "R1", "places": [], "status": "sending"}])
    assert faults["R1"] == "sending with no reason"
    _, faults = checked([{"label": "R1", "places": [], "status": "send"}])
    assert faults["R1"] == f"places is empty but status is send, {NO_RG}"
