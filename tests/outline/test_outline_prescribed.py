"""Step 1b: the lines the find step is shown, every refusal of its answer, and the parts the reading already named."""

from __future__ import annotations

import pytest
from outlinekit import part

from fact_extractor.bid.manifest import BidDocument
from fact_extractor.outline.prescribed import PART_KINDS, buyers_words, check_found, find_input, found_from_reading, prescribed_parts

UNITS = {1: [{"id": "p1.1", "kind": "heading", "text": "1. Format"},
             {"id": "p1.2", "kind": "sentence", "text": "The response   must have\ntwo volumes."},
             {"id": "p1.3", "kind": "sentence", "text": "Volume 1 is technical."},
             {"id": "p1.4", "kind": "list_item", "text": "a) a cover letter"},
             {"id": "p1.5", "kind": "table_row", "text": "Section 3 | Technical | 10 pages"},
             {"id": "p1.6", "kind": "table_row", "text": "Section 4 | Price | 2 pages"}]}
REFS = {"d1:p1.1", "d1:p1.2", "d1:p1.5"}


def doc(no, label="", playbook="rfp"):
    return BidDocument(no, f"doc{no}", f"f{no}", f"f{no}.pdf", "", playbook=playbook, label=label)


def good(**changes):
    return {"title": "Technical", "kind": "section", "contains": "how", "cite": ["d1:p1.2"], **changes}


def test_find_input_is_every_unit_of_every_document_in_order_one_line_each():
    assert find_input([doc(1, "RFP"), doc(2)], {**UNITS, 2: [{"id": "p1.1", "text": "Addendum"}]}).split("\n") == [
        "THE BUYER'S DOCUMENTS, every line in order (ref | kind | text). A line of kind heading starts a section.",
        "== document 1: RFP (rfp)", "d1:p1.1 | heading | 1. Format", "d1:p1.2 | sentence | The response must have two volumes.",
        "d1:p1.3 | sentence | Volume 1 is technical.", "d1:p1.4 | list_item | a) a cover letter",
        "d1:p1.5 | table_row | Section 3 | Technical | 10 pages", "d1:p1.6 | table_row | Section 4 | Price | 2 pages",
        "== document 2: doc2 (rfp)", "d2:p1.1 |  | Addendum"]


def test_a_clean_answer_has_no_problems():
    a = {"prescribed": "yes", "why": "w", "parts": [good(), good(title="Price", kind="form", cite=["d1:p1.1", "d1:p1.5"])]}
    assert check_found(a, REFS) == []
    assert check_found({"prescribed": "no", "parts": []}, REFS) == []


@pytest.mark.parametrize("answer, problems", [
    ("text", ["the answer is not a JSON object"]),
    (None, ["the answer is not a JSON object"]),
    ({"prescribed": "maybe", "parts": []}, ["prescribed 'maybe' is not yes, partly or no"]),
    ({"prescribed": "yes"}, ["parts is not a list"]),
    ({"prescribed": "yes", "parts": "x"}, ["parts is not a list"]),
    ({"prescribed": "partly", "parts": []}, ["prescribed is partly but parts is empty"]),
    ({"prescribed": "no", "parts": [good()]}, ["prescribed is no but parts is not empty"]),
    ({"prescribed": "yes", "parts": ["x"]}, ["part 1 is not an object"]),
    ({"prescribed": "yes", "parts": [good(title=" ")]}, ["part 1 has no title"]),
    ({"prescribed": "yes", "parts": [good(title=None)]}, ["part 1 has no title"]),
    ({"prescribed": "yes", "parts": [good(kind="chapter")]},
     [f"part 1 \"Technical\": kind 'chapter' is not one of {PART_KINDS}"]),
    ({"prescribed": "yes", "parts": [good(cite=[])]}, ['part 1 "Technical": no cite (a list of refs is needed)']),
    ({"prescribed": "yes", "parts": [good(cite="d1:p1.2")]}, ['part 1 "Technical": no cite (a list of refs is needed)']),
    ({"prescribed": "yes", "parts": [good(cite=["d1:p1.2", 5])]}, ['part 1 "Technical": no cite (a list of refs is needed)']),
    ({"prescribed": "yes", "parts": [good(cite=["d1:p1.2", "d1:p9.9"])]}, ['part 1 "Technical": cite d1:p9.9 is not a line you were given']),
])
def test_every_refusal_of_the_find_answer(answer, problems):
    assert check_found(answer, REFS) == problems


def test_the_problems_of_several_parts_come_in_the_order_of_the_parts():
    a = {"prescribed": "no", "parts": [good(title=None, kind="x", cite=["d9:p1"]), 7, good(kind="y")]}
    assert check_found(a, REFS) == [
        "prescribed is no but parts is not empty", "part 1 has no title", f"part 1: kind 'x' is not one of {PART_KINDS}",
        "part 1: cite d9:p1 is not a line you were given", "part 2 is not an object", f"part 3 \"Technical\": kind 'y' is not one of {PART_KINDS}"]


def test_the_buyers_words_for_a_table_row_stand_alone():
    p = part("V / 3", "V", "3", "Technical")
    assert buyers_words(_at(p, "p1.5"), UNITS) == "Section 3 | Technical | 10 pages"


def test_the_buyers_words_for_a_sentence_run_to_the_next_list_item_row_or_heading():
    assert buyers_words(_at(part("V / 1", "V", "1", "Format"), "p1.2"), UNITS) == "The response must have two volumes. Volume 1 is technical."


def test_the_buyers_words_are_empty_for_a_unit_not_in_the_document_and_cut_at_900_characters():
    assert buyers_words(_at(part("V / 1", "V", "1", "Format"), "p9.9"), UNITS) == ""
    assert buyers_words(_at(part("V / 1", "V", "1", "Format"), "p1.2"), {}) == ""
    long = {1: [{"id": "p1.1", "kind": "sentence", "text": "x" * 2000}]}
    assert len(buyers_words(_at(part("V / 1", "V", "1", "Format"), "p1.1"), long)) == 900


def test_at_most_six_units_make_the_buyers_words():
    units = {1: [{"id": f"p1.{n}", "kind": "sentence", "text": f"s{n}"} for n in range(1, 10)]}
    assert buyers_words(_at(part("V / 1", "V", "1", "Format"), "p1.1"), units) == "s1 s2 s3 s4 s5 s6"


def _at(p, cite):
    from dataclasses import replace

    return replace(p, cite=cite)


def test_the_found_outline_from_the_reading_has_one_part_for_each_part_the_reading_named():
    parts = [_at(part("Volume 1 / 3", "Volume 1", "3", "Technical"), "p1.5"), _at(part("Volume 1 / 4", "Volume 1", "4. Management", "Management"), "p1.2")]
    found = found_from_reading(parts, UNITS)
    assert found["prescribed"] == "yes" and found["from_reading"] is True and found["order_rule"] == ""
    assert found["parts"] == [
        {"title": "3 Technical", "kind": "not said", "contains": "Section 3 | Technical | 10 pages", "answers": "", "group": "Volume 1",
         "limit": "10 pages", "cite": ["d1:p1.5"]},
        {"title": "4. Management", "kind": "not said", "contains": "The response must have two volumes. Volume 1 is technical.",
         "answers": "", "group": "Volume 1", "limit": "10 pages", "cite": ["d1:p1.2"]}]
    assert check_found(found, REFS) == ['part 1 "3 Technical": kind \'not said\' is not one of ' + str(PART_KINDS),
                                        'part 2 "4. Management": kind \'not said\' is not one of ' + str(PART_KINDS)]  # a kind is for the model to say


def test_prescribed_parts_are_numbered_from_one_counting_what_is_not_an_object():
    found = {"parts": [{"title": "a"}, "x", {"title": "c"}]}
    assert prescribed_parts(found) == [("P1", {"title": "a"}), ("P3", {"title": "c"})]
    assert prescribed_parts(None) == [] and prescribed_parts({}) == [] and prescribed_parts({"parts": "x"}) == []
