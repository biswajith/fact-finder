"""Steps 3 and 4: what the placing step is shown for a batch, every refusal of its answer, and the bucket an item went to."""

from __future__ import annotations

import pytest
from stepkit import small

from fact_extractor.outline.placing import BATCH, BUCKET_OF_STATUS, NO_PLACE, bucket, check_placements, place_input

PARTS = [{"key": "S1", "title": "Technical", "kind": "section", "limit": "10 pages", "buyer_words": "how it works"},
         {"key": "S2", "title": "Price", "kind": "form", "limit": ""}]
GROUPS = [{"key": "V1", "title": "Volume 1", "parts": ["S1", "S2"]}]
ASKED = ["R1", "R2", "G1"]


def checked(rows, asked=ASKED):
    return check_placements({"placements": rows}, asked, part_keys=["S1", "S2"], group_keys=["V1"])


def test_the_constants_the_trial_uses():
    assert BATCH == 50 and NO_PLACE == ("left out", "no response", "sending")


def test_place_input_lists_the_parts_the_groups_and_each_item_with_what_the_matrix_says():
    batch = small().answer_items
    assert place_input(PARTS, GROUPS, batch, returned={"S2": ["Form P"]}).split("\n") == [
        "THE PARTS (key | title | kind | limit, then what it is returned as and the buyer's words for it where given)",
        "S1 | Technical | section | limit: 10 pages | the buyer's words: how it works", "S2 | Price | form | limit: none | returned as: Form P",
        "", "GROUPS OF PARTS (key | title | parts in it)", "V1 | Volume 1 | S1, S2", "",
        "ITEMS (label | kind | the heading it comes from | text | compliance matrix says)",
        'R1 | requirement | under "3. Requirements" | The system must report positions every 30 seconds | Technical; the whole proposal',
        "R2 | requirement | heading not known | Data must be kept for 7 years | no place given",
        'G1 | gate | under "3. Requirements" | Bidders must hold ISO 27001 | no place given']


def test_place_input_adds_the_faults_of_the_earlier_answer_for_the_asked_again_labels():
    out = place_input(PARTS, [], small().answer_items[:1], faults={"R1": "not answered", "R2": "answered more than once"})
    assert out.split("\n")[-4:] == ["", "FAULTS IN YOUR EARLIER ANSWER (answer again for exactly the labels above, once each):",
                                    "R1: not answered", "R2: answered more than once"]
    assert "GROUPS OF PARTS" not in out and "FAULTS" not in place_input(PARTS, [], small().answer_items, faults={})


def test_a_clean_answer_gives_every_label_its_places_or_its_status_and_reason():
    good, faults = checked([{"label": "R1", "places": ["S1", "V1"]}, {"label": "R2", "places": ["whole"]},
                            {"label": "G1", "places": [], "status": "left out", "reason": " how it is sent "}])
    assert faults == {} and good == {"R1": {"places": ["S1", "V1"], "status": "", "reason": ""}, "R2": {"places": ["whole"], "status": "", "reason": ""},
                                     "G1": {"places": [], "status": "left out", "reason": "how it is sent"}}


@pytest.mark.parametrize("answer", [None, {}, {"placements": "x"}, [], "x"])
def test_with_no_list_of_placements_every_label_has_no_answer(answer):
    good, faults = check_placements(answer, ASKED, part_keys=["S1"], group_keys=[])
    assert good == {} and faults == {lab: "no answer (the placements list is missing)" for lab in ASKED}


@pytest.mark.parametrize("row, fault", [
    ({"label": "R1", "places": "S1"}, "places is not a list of words"),
    ({"label": "R1", "places": ["S1", 2]}, "places is not a list of words"),
    ({"label": "R1"}, "places is not a list of words"),
    ({"label": "R1", "places": []}, 'places is empty but status is missing, not "left out", "no response" or "sending"'),
    ({"label": "R1", "places": [], "status": "  "}, 'places is empty but status is missing, not "left out", "no response" or "sending"'),
    ({"label": "R1", "places": [], "status": "dropped"}, 'places is empty but status is dropped, not "left out", "no response" or "sending"'),
    ({"label": "R1", "places": [], "status": 3}, 'places is empty but status is 3, not "left out", "no response" or "sending"'),
    ({"label": "R1", "places": [], "status": "left out"}, "left out with no reason"),
    ({"label": "R1", "places": [], "status": "no response", "reason": " "}, "no response with no reason"),
    ({"label": "R1", "places": ["S1"], "status": "left out"}, "a status given together with a place"),
    ({"label": "R1", "places": ["S1", "S7", "x"]}, "not a part or group you were given: S7, x"),
    ({"label": "R1", "places": ["whole", "S1"]}, "whole given together with another place"),
])
def test_every_refusal_of_a_placement(row, fault):
    good, faults = checked([row, {"label": "R2", "places": ["S2"]}, {"label": "G1", "places": ["S1"]}])
    assert faults == {"R1": fault} and set(good) == {"R2", "G1"}


def test_a_label_answered_twice_is_refused_both_times_and_a_label_not_asked_is_noted():
    good, faults = checked([{"label": "R1", "places": ["S1"]}, {"label": "R1", "places": ["S2"]}, {"label": "R2", "places": ["S1"]},
                            {"label": "X9", "places": ["S1"]}, {"label": None, "places": []}, "junk"])
    assert faults == {"R1": "answered more than once", "?X9": "a label that was not asked", "?None": "a label that was not asked",
                      "G1": "not answered"}
    assert set(good) == {"R2"}


def test_a_status_given_with_places_that_are_a_status_in_a_non_string_is_read_as_text():
    good, faults = checked([{"label": "R1", "places": ["S1"], "status": 0}, {"label": "R2", "places": ["S1"], "status": None},
                            {"label": "G1", "places": ["S1"], "status": ""}])
    assert faults == {"R1": "a status given together with a place"} and set(good) == {"R2", "G1"}


def test_a_label_is_answered_in_place_or_not_answered_never_both():
    good, faults = checked([{"label": "R1", "places": ["S9"]}])
    assert faults == {"R1": "not a part or group you were given: S9", "R2": "not answered", "G1": "not answered"} and good == {}


@pytest.mark.parametrize("places, status, expected", [
    ([], "left out", "left_out"), ([], "no response", "no_response"), ([], "sending", "sending"), ([], "not criteria", "not_criteria"),
    (["whole"], "", "whole"), (["V1"], "", "group"), (["V1", "V2"], "", "group"), (["S1"], "", "in_parts"), (["S1", "V1"], "", "in_parts"),
    (["whole", "S1"], "", "in_parts")])
def test_bucket_says_where_an_item_went(places, status, expected):
    assert bucket(places, status, ["V1", "V2"]) == expected


def test_every_status_has_a_bucket():
    assert BUCKET_OF_STATUS == {"left out": "left_out", "no response": "no_response", "sending": "sending", "not criteria": "not_criteria"}


def test_a_label_for_sending_is_accepted_with_a_reason_and_refused_without_one():
    good, faults = checked([{"label": "R1", "places": [], "status": "sending", "reason": " two files "}])
    assert good["R1"] == {"places": [], "status": "sending", "reason": "two files"} and faults == {"R2": "not answered", "G1": "not answered"}
    _, faults = checked([{"label": "R1", "places": [], "status": "sending"}])
    assert faults["R1"] == "sending with no reason"
    _, faults = checked([{"label": "R1", "places": [], "status": "send"}])
    assert faults["R1"] == 'places is empty but status is send, not "left out", "no response" or "sending"'
