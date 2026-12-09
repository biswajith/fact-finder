"""Step 2: what the structure step is shown, every refusal of its answer, and the readers of an accepted answer."""

from __future__ import annotations

import copy
from dataclasses import replace

import pytest
from stepkit import small

from fact_extractor.bid.manifest import BidDocument
from fact_extractor.outline.prescribed import PART_KINDS
from fact_extractor.outline.shaping import (FormRows, check_structure, form_rows, groups_of, item_line, labels_of, parts_block,
                                            returned_by_part, rows_lines, structure_input)

FOUND = {"prescribed": "yes", "why": "the RFP   lists them", "order_rule": "in this order",
         "parts": [{"title": "Technical", "kind": "section", "contains": "how it works", "answers": "", "group": "Vol 1", "cite": ["d1:p1.2", "d1:p1.3"]},
                   {"title": "Price form", "kind": "form", "contains": "the prices", "answers": "section 5", "group": "", "cite": ["d1:p1.5"]}]}


NO_P1 = 'P1 "Technical": no part comes from it and it is in neither returned_as nor not_parts'


def answer(**changes):
    """A structure answer with nothing wrong in it, with `changes` put over it."""
    a = {"source": "buyer", "why": "w",
         "parts": [{"key": "S1", "title": "Technical", "kind": "section", "proposed": False, "from": ["P1"], "note": "", "purpose": ""},
                   {"key": "S2", "title": "Price", "kind": "form", "proposed": False, "from": ["P2"], "purpose": "the unit prices of every service"}],
         "attachments": [{"ref": "T1", "what": "price table", "decision": "send back", "as": "form", "part": "S2", "reason": "the prices go in it"},
                         {"ref": "H2", "what": "scoring rules", "decision": "read only", "as": "", "part": "", "reason": "for reading"}],
         "not_parts": [], "returned_as": [], "groups": []}
    return {**copy.deepcopy(a), **changes}


def one_part(**changes):
    """The answer with the Technical part only, and no attachment sent back as the Price part."""
    a = answer(attachments=[], **changes)
    a["parts"] = a["parts"][:1]
    return a


def part_with(n, **changes):
    a = answer()
    a["parts"][n].update(changes)
    return a


# ---- the input


def test_structure_input_shows_the_prescribed_outline_the_documents_headings_tables_facts_and_items():
    g = replace(small(), buyer_docs=[BidDocument(1, "rfp1", "f", "f.pdf", "", playbook="rfp", label="RFP"), BidDocument(2, "doc2", "f", "f", "")])
    assert structure_input("the whole response", g, FOUND).split("\n") == [
        "The response to plan: the whole response", "", "THE OUTLINE THE BUYER PRESCRIBES (found by reading the buyer's documents)",
        "prescribed: yes. the RFP lists them", "order or format rule: in this order",
        "P1 | Technical | section | group: Vol 1 | the buyer's words: how it works | answers: none | from: d1:p1.2, d1:p1.3",
        "P2 | Price form | form | group: none | the buyer's words: the prices | answers: section 5 | from: d1:p1.5",
        "", "THE CUSTOMER'S OWN SECTIONS", "none", "", "THE BUYER'S DOCUMENTS", "1 | RFP | rfp", "2 | doc2 | rfp",
        "", "HEADINGS (ref | document | page | title | units under it)", "H1 | d1 | p2 | 3. Requirements | 4", "H2 | d1 | p3 | 4. Evaluation | 2",
        "", "TABLES, every row in full (a table's header line: ref | document | page | under heading | rows; then one row per line)",
        "T1 | d1 | p3 | 4. Evaluation | 2 rows", "  Technical | 60", "  Price | 40",
        "", "WHAT THE BUYER SAYS ABOUT SUBMISSION AND LAYOUT (fact id | category | text)", "f_s1 | S | Send two copies",
        "f_e1 | E | Scored out of 100",
        "", "WHAT HAS TO BE ANSWERED (label | kind | the heading it comes from | text)",
        'R1 | requirement | under "3. Requirements" | The system must report positions every 30 seconds',
        "R2 | requirement | heading not known | Data must be kept for 7 years",
        'G1 | gate | under "3. Requirements" | Bidders must hold ISO 27001',
        "", "STATEMENTS ABOUT HOW THE RESPONSE IS EVALUATED (label | text)", "C1 | Technical approach (60 points)", "C2 | Price (40 points)"]


def test_structure_input_when_the_find_step_failed_or_found_nothing():
    g = small()
    assert "not found: the step failed\n\nTHE CUSTOMER'S OWN SECTIONS" in structure_input("x", g, None)
    none = structure_input("x", g, {"prescribed": "no", "why": "nothing", "parts": []})
    assert "prescribed: no. nothing\n(none)\n\nTHE CUSTOMER'S OWN SECTIONS" in none and "order or format rule" not in none


def test_structure_input_says_none_for_a_missing_order_rule_and_reads_only_the_object_parts():
    found = {"prescribed": "partly", "why": None, "parts": ["x", {"title": "A", "kind": "section", "cite": []}]}
    lines = structure_input("x", small(), found).split("\n")
    assert lines[3:6] == ["prescribed: partly. ", "order or format rule: none",
                          "P2 | A | section | group: none | the buyer's words:  | answers: none | from: "]


def test_item_line_and_the_criteria_text_are_not_cut():
    e = small().items[0]
    assert item_line(e) == 'R1 | requirement | under "3. Requirements" | The system must report positions every 30 seconds'
    assert item_line(replace(e, heading="")).startswith("R1 | requirement | heading not known | ")


# ---- check_structure: one refusal at a time


def test_a_clean_structure_has_no_problems_with_or_without_a_prescribed_outline():
    assert check_structure(answer(), FOUND) == []
    proposed = answer(source="proposed")
    for p in proposed["parts"]:
        p.update({"from": [], "proposed": True})
    assert check_structure(proposed) == [] and check_structure(proposed, {"prescribed": "no", "parts": []}) == []
    assert check_structure(one_part(not_parts=[{"label": "P2", "reason": "the response as a whole"}]), FOUND) == []
    returned = one_part(returned_as=[{"label": "P2", "name": "Form P", "why": "words", "parts": ["S1"], "purpose": "the prices"}])
    assert check_structure(returned, FOUND) == []


def test_a_proposed_part_with_no_origin_is_clean():
    a = part_with(1, **{"from": [], "proposed": True})
    assert check_structure(a, FOUND) == ['P2 "Price form": no part comes from it and it is in neither returned_as nor not_parts']
    assert check_structure(a) == ["S1: from 'P1' is not a P label you were given"]  # with nothing prescribed there is no P label


@pytest.mark.parametrize("s", [{}, {"parts": []}, {"parts": "x"}])
def test_no_list_of_parts(s):
    assert check_structure(s) == ["there is no list of parts"]


@pytest.mark.parametrize("a, problems", [
    (part_with(0, key="S2"), ["key S2 used twice"]),
    (part_with(0, key="part one"), ["part 1 has the key 'part one', not S<n>"]),
    (part_with(0, key=None), ["part 1 has the key None, not S<n>"]),
    (part_with(0, kind="chapter"), [f"S1: kind 'chapter' is not one of {PART_KINDS}"]),
    (part_with(0, title=""), ["S1: no title"]),
    (part_with(0, title=3), ["S1: no title"]),
    (part_with(0, **{"from": "P1"}), ["S1: from 'P1' is not a list of P labels", NO_P1]),
    (part_with(0, **{"from": [1]}), ["S1: from [1] is not a list of P labels", NO_P1]),
    (part_with(0, **{"from": []}), ["S1: from is empty but the part is not marked proposed", NO_P1]),
    (part_with(0, **{"from": ["P9"]}), ["S1: from 'P9' is not a P label you were given", NO_P1]),
    (part_with(0, **{"from": ["P2"]}), ["P2 is answered more than once (S1, S2)", NO_P1]),
    (answer(source="mixed"), ["source 'mixed' is not buyer, customer or proposed"]),
])
def test_every_refusal_of_a_part(a, problems):
    assert check_structure(a, FOUND) == problems


def test_a_part_that_is_not_an_object_is_skipped_after_one_problem():
    a = answer()
    a["parts"].append("S3")
    assert check_structure(a, FOUND) == ["part 3 is not an object"]


@pytest.mark.parametrize("not_parts, problems", [
    ("x", ["not_parts is not a list"]),
    ([{"label": "P9", "reason": "r"}], ["not_parts: 'P9' is not a P label you were given"]),
    (["P1"], ["not_parts: None is not a P label you were given"]),
    ([{"label": "P1"}], ["not_parts: P1 has no reason"]),
    ([{"label": "P1", "reason": " "}], ["not_parts: P1 has no reason"]),
])
def test_every_refusal_of_not_parts(not_parts, problems):
    a = answer(not_parts=not_parts, attachments=[])
    a["parts"] = a["parts"][1:]
    a["parts"][0]["key"] = "S1"
    assert check_structure(a, FOUND)[:len(problems)] == problems


def test_a_part_that_is_also_not_a_part_is_answered_twice():
    a = answer(not_parts=[{"label": "P1", "reason": "the response as a whole"}])
    assert check_structure(a, FOUND) == ["P1 is answered more than once (S1, not_parts)"]


GOOD_RETURNED = {"label": "P2", "name": "Form P", "why": "the buyer's words", "parts": ["S1"], "purpose": "the prices, line by line"}


def returned_answer(entry):
    return one_part(returned_as=[entry])


@pytest.mark.parametrize("returned, problems", [
    ("x", ["returned_as is not a list: send a list, empty when there is none"]),
    (["x"], ['returned_as entry 1 is not an object: send {"label", "name", "parts", "why"}']),
    ({**GOOD_RETURNED, "label": "P9"}, ["returned_as entry 1: label 'P9' is not a P label you were given; use one of P1, P2"]),
    ({**GOOD_RETURNED, "name": " "}, ['returned_as P2: "name" is empty; send the buyer\'s name for the form, template or file']),
    ({**GOOD_RETURNED, "name": 4}, ['returned_as P2: "name" is empty; send the buyer\'s name for the form, template or file']),
    ({**GOOD_RETURNED, "why": ""}, ['returned_as P2: "why" is empty; send the buyer\'s words that say these parts are answered in it']),
    ({**GOOD_RETURNED, "parts": []}, ['returned_as P2: "parts" must be a non-empty list of part keys, for example ["S1"]']),
    ({**GOOD_RETURNED, "parts": "S1"}, ['returned_as P2: "parts" must be a non-empty list of part keys, for example ["S1"]']),
    ({**GOOD_RETURNED, "parts": ["S1", 2]}, ['returned_as P2: "parts" must be a non-empty list of part keys, for example ["S1"]']),
    ({**GOOD_RETURNED, "parts": ["S7"]}, ["returned_as P2: part S7 does not exist; use only keys of your own parts (S1)"]),
    ({**GOOD_RETURNED, "parts": ["S1", "S1"]}, ['returned_as P2: a part is named twice in "parts"; name each part once']),
])
def test_every_refusal_of_returned_as(returned, problems):
    a = returned_answer(returned) if isinstance(returned, dict) else one_part(returned_as=returned)
    got = check_structure(a, FOUND)
    assert [p for p in got if not p.startswith("P")] == problems


def test_a_returned_form_with_no_label_is_not_counted_as_answered():
    a = returned_answer({**GOOD_RETURNED, "label": "P9"})
    assert check_structure(a, FOUND)[-1] == 'P2 "Price form": no part comes from it and it is in neither returned_as nor not_parts'


def test_a_prescribed_item_that_nothing_answers_is_a_problem_only_when_the_buyer_prescribes():
    a = one_part()
    assert check_structure(a, FOUND) == ['P2 "Price form": no part comes from it and it is in neither returned_as nor not_parts']
    assert check_structure(a, {**FOUND, "prescribed": "no"}) == []


@pytest.mark.parametrize("groups, problems", [
    ("x", ["groups is not a list"]),
    (["x"], ["a group is not an object"]),
    ([{"key": "", "title": "t", "parts": []}], ["a group has the key ''"]),
    ([{"key": 4, "title": "t"}], ["a group has the key 4"]),
    ([{"key": "V1", "title": "t"}, {"key": "V1", "title": "u"}], ["group key V1 used twice"]),
    ([{"key": "S1", "title": "t"}], ["group key S1 is also a part key or a reserved word"]),
    ([{"key": "whole", "title": "t"}], ["group key whole is also a part key or a reserved word"]),
    ([{"key": "V1", "title": ""}], ["group V1: no title"]),
    ([{"key": "V1", "title": "t", "parts": ["S1", "S9"]}], ["group V1: part S9 does not exist"]),
    ([{"key": "V1", "title": "t", "parts": ["S1"]}, {"key": "V2", "title": "u", "parts": ["S1"]}], ["part S1 is in two groups (V1 and V2)"]),
])
def test_every_refusal_of_groups(groups, problems):
    assert check_structure(answer(groups=groups), FOUND) == problems


PURPOSE_ASK = "what kind of requirement is answered in it rather than in the written parts"


@pytest.mark.parametrize("purpose", [None, "", "  ", 4])
def test_a_form_attachment_or_table_part_with_no_purpose_is_refused(purpose):
    for kind in ("form", "attachment", "table"):
        assert check_structure(part_with(1, kind=kind, purpose=purpose), FOUND) == [
            f"S2: purpose is empty; say in one sentence what this {kind} is for and {PURPOSE_ASK}"]


def test_a_section_needs_no_purpose():
    a = answer()
    del a["parts"][0]["purpose"]
    assert check_structure(a, FOUND) == []


def test_a_returned_file_with_no_purpose_is_refused():
    a = returned_answer({k: v for k, v in GOOD_RETURNED.items() if k != "purpose"})
    assert check_structure(a, FOUND) == [f"returned_as P2: purpose is empty; say in one sentence what this file is for and {PURPOSE_ASK}"]
    assert check_structure(returned_answer({**GOOD_RETURNED, "purpose": " "}), FOUND)[-1].startswith("returned_as P2: purpose is empty;")


SENT_BACK = {"ref": "T1", "what": "price table", "decision": "send back", "as": "form", "part": "S2", "reason": "the prices go in it"}


@pytest.mark.parametrize("attachments, problems", [
    ("x", ["attachments is not a list: send a list, empty when there is none"]),
    ([SENT_BACK, "T2"], ["attachments entry 2 is not an object"]),
    ([{**SENT_BACK, "decision": "keep"}], ["attachments T1: decision 'keep' is not \"send back\" or \"read only\""]),
    ([{**SENT_BACK, "decision": None}], ["attachments T1: decision None is not \"send back\" or \"read only\""]),
    ([{**SENT_BACK, "part": "S7"}], ["attachments T1: part 'S7' is not one of your parts (S1, S2); give one of them, or empty"]),
    ([{**SENT_BACK, "part": None}], ["attachments T1: part None is not one of your parts (S1, S2); give one of them, or empty"]),
])
def test_every_refusal_of_attachments(attachments, problems):
    assert check_structure(answer(attachments=attachments), FOUND) == problems


def test_an_attachment_may_name_no_part_and_attachments_may_be_left_out():
    assert check_structure(answer(attachments=[{**SENT_BACK, "decision": "read only", "part": ""}]), FOUND) == []
    a = answer()
    del a["attachments"]
    assert check_structure(a, FOUND) == []


NAMES_S15 = "names S15, which is not one of your parts (S1, S2); name only parts you made"


@pytest.mark.parametrize("a, where", [
    (part_with(0, note="return a redline separately as S15"), "parts S1 note"),
    (part_with(0, limit="as for S15, 5 pages"), "parts S1 limit"),
    (part_with(1, purpose="the prices of S15"), "parts S2 purpose"),
    (answer(attachments=[{**SENT_BACK, "what": "the S15 table"}]), "attachments T1 what"),
    (answer(attachments=[{**SENT_BACK, "reason": "sent back as S15"}]), "attachments T1 reason"),
    (answer(attachments=[{**SENT_BACK, "as": "S15"}]), "attachments T1 as"),
    (returned_answer({**GOOD_RETURNED, "why": "S15 is answered in it"}), "returned_as P2 why"),
    (returned_answer({**GOOD_RETURNED, "purpose": "S15 and S1"}), "returned_as P2 purpose"),
    (returned_answer({**GOOD_RETURNED, "name": "Form S15"}), "returned_as P2 name"),
    (answer(why="laid out as S15 says"), "why"),
])
def test_a_part_named_in_a_text_that_is_not_one_of_the_parts_is_refused(a, where):
    keys = "(S1)" if where.startswith("returned_as") else "(S1, S2)"
    assert check_structure(a, FOUND) == [f"{where}: {NAMES_S15.replace('(S1, S2)', keys)}"]


def test_a_not_part_reason_that_names_a_missing_part_is_refused_once_per_name():
    a = one_part(not_parts=[{"label": "P2", "reason": "the whole response, S3 and S3 and S1 and S12a"}])
    assert check_structure(a, FOUND) == ["not_parts P2 reason: names S3, which is not one of your parts (S1); name only parts you made"]


def test_the_problems_come_in_the_order_the_checks_run():
    a = answer(source="x", groups="y", not_parts="z", returned_as="w", attachments="v", why="see S9")
    a["parts"][0]["kind"] = "q"
    a["parts"][1]["purpose"] = ""
    assert check_structure(a, FOUND) == [
        f"S1: kind 'q' is not one of {PART_KINDS}", "not_parts is not a list", "returned_as is not a list: send a list, empty when there is none",
        "source 'x' is not buyer, customer or proposed", "groups is not a list",
        f"S2: purpose is empty; say in one sentence what this form is for and {PURPOSE_ASK}",
        "attachments is not a list: send a list, empty when there is none",
        "why: names S9, which is not one of your parts (S1, S2); name only parts you made"]


# ---- readers of an accepted answer


def test_labels_of_keeps_the_strings_of_a_list():
    assert labels_of(["a", 1, None, "b"]) == ["a", "b"] and labels_of("a") == [] and labels_of(None) == []


def test_groups_of_keeps_the_groups_with_a_key():
    assert groups_of(None) == [] and groups_of({"groups": "x"}) == [] and groups_of({}) == []
    assert groups_of({"groups": [{"key": "V1"}, "x", {"key": 3}, {"title": "t"}]}) == [{"key": "V1"}]


def test_returned_by_part_lists_the_name_and_purpose_of_the_files_each_part_is_returned_as():
    s = {"returned_as": [{"name": "Form P", "parts": ["S1", "S2"], "purpose": "the prices"}, {"name": "Annex", "parts": ["S2", 4]},
                         {"name": 5, "parts": ["S9"]}, "x"]}
    assert returned_by_part(s) == {"S1": [{"name": "Form P", "purpose": "the prices"}],
                                   "S2": [{"name": "Form P", "purpose": "the prices"}, {"name": "Annex", "purpose": ""}]}
    assert returned_by_part(None) == {} and returned_by_part({"returned_as": "x"}) == {}


PARTS = [{"key": "S1", "title": "Technical", "kind": "section", "limit": "10 pages", "buyer_words": "how it works"},
         {"key": "S2", "title": "Price", "kind": "form", "limit": "", "purpose": "the unit prices"}]


def test_parts_block_has_a_line_for_each_part_and_the_groups_under_them():
    returned = {"S2": [{"name": "Form P", "purpose": "the prices"}, {"name": "Annex", "purpose": ""}]}
    assert parts_block(PARTS, [{"key": "V1", "title": "Volume 1", "parts": ["S1", "S2"]}], returned).split("\n") == [
        "S1 | Technical | section | limit: 10 pages | the buyer's words: how it works",
        "S2 | Price | form | limit: none | for: the unit prices | returned as: Form P (for: the prices); Annex",
        "", "GROUPS OF PARTS (key | title | parts in it)", "V1 | Volume 1 | S1, S2"]
    assert parts_block(PARTS[1:]) == "S2 | Price | form | limit: none | for: the unit prices"


def test_parts_block_reads_the_purposes_given_in_place_of_the_parts_own():
    assert parts_block(PARTS, purposes={"S1": "how it works"}).split("\n") == [
        "S1 | Technical | section | limit: 10 pages | for: how it works | the buyer's words: how it works",
        "S2 | Price | form | limit: none"]


def test_parts_block_shows_the_rows_of_a_parts_form_under_it():
    rows = {"S2": FormRows(("T1", "T3"), ("Item | Unit price", "x" * 130))}
    assert parts_block(PARTS, rows=rows).split("\n")[1:] == [
        "S2 | Price | form | limit: none | for: the unit prices", "  rows of its form (T1, T3, 2 rows):",
        "    Item | Unit price", "    " + "x" * 120]


def test_rows_lines_show_forty_rows_and_count_the_rest():
    r = FormRows(("T1",), tuple(f"row {n}" for n in range(1, 44)))
    lines = rows_lines(r, "  ")
    assert len(lines) == 41 and lines[0] == "  row 1" and lines[39] == "  row 40" and lines[40] == "  ... and 3 more rows"
    assert rows_lines(FormRows(("T1",), tuple(f"r{n}" for n in range(40))))[-1] == "r39"


def test_form_rows_follow_the_t_refs_of_each_part_to_the_gathered_tables():
    tables = [{"ref": "T1", "all_rows": ["a | 1", "b | 2"]}, {"ref": "T2", "all_rows": ["c | 3"]}, {"ref": "T3"}]
    assert form_rows({"S1": ["T2", "T1"], "S2": [], "S3": ["T9", "T3"]}, tables) == {
        "S1": FormRows(("T2", "T1"), ("c | 3", "a | 1", "b | 2")), "S3": FormRows(("T9", "T3"), ())}


# ---- check_structure: the buyer's outline is the outline

HEADINGS = [{"ref": "H1", "title": "4.2.1. Implementation Methodology"}, {"ref": "H2", "title": "5 Support Levels"},
            {"ref": "H3", "title": "Section 6 Vendor Requirements"}]


def with_proposed(title, **changes):
    """The clean answer plus a proposed part S3 of this title."""
    a = answer(**changes)
    a["parts"].append({"key": "S3", "title": title, "kind": "section", "proposed": True, "from": [], "note": "", "purpose": ""})
    return a


def heading_problem(key, title, ref, heading):
    return (f'{key} "{title}": it is a heading of the buyer\'s documents ({ref} "{heading}"), not a part of the response: remove this part. '
            "Its items are answered in the prescribed part they belong to, where the plan step may make it a subsection")


@pytest.mark.parametrize("title, ref, heading", [
    ("4.2.1 Implementation Methodology", "H1", "4.2.1. Implementation Methodology"),  # the same words, numbering written another way
    ("implementation methodology", "H1", "4.2.1. Implementation Methodology"),  # numbering left off, case aside
    ("4.2.1 How we will deliver", "H1", "4.2.1. Implementation Methodology"),  # a numbered reference to a section
    ("Section 6 vendor requirements", "H3", "Section 6 Vendor Requirements"),
    ("Support Levels!", "H2", "5 Support Levels"),
])
def test_a_proposed_part_that_is_a_heading_of_the_buyers_documents_is_refused_and_a_corrected_answer_is_accepted(title, ref, heading):
    assert check_structure(with_proposed(title), FOUND, HEADINGS) == [heading_problem("S3", title, ref, heading)]
    assert check_structure(with_proposed("Risk register"), FOUND, HEADINGS) == []  # a proposed part that is no heading of theirs
    assert check_structure(answer(), FOUND, HEADINGS) == []  # the heading's part removed


def test_a_part_that_comes_from_a_prescribed_item_may_be_titled_as_a_heading():
    a = part_with(0, title="4.2.1 Implementation Methodology")
    assert check_structure(a, FOUND, HEADINGS) == []


def test_a_proposed_part_titled_as_a_heading_is_allowed_when_the_buyer_prescribes_no_outline():
    for found in (None, {"prescribed": "no", "parts": []}, {"prescribed": "partly", "parts": []}):
        proposed = answer(source="proposed", returned_as=[])
        for p in proposed["parts"]:
            p.update({"from": [], "proposed": True})
        proposed["parts"][0]["title"] = "4.2.1 Implementation Methodology"
        assert check_structure(proposed, found, HEADINGS) == []


def returned_naming(*keys):
    return {"label": "P2", "name": "Form P", "why": "words", "parts": list(keys), "purpose": "the prices"}


def test_returned_as_that_names_proposed_parts_is_refused_and_one_that_names_prescribed_parts_is_accepted():
    a = with_proposed("Risk register", returned_as=[returned_naming("S3")], attachments=[])
    a["parts"].pop(1)  # P2 is answered by the returned file only
    assert check_structure(a, FOUND) == [
        "returned_as P2: names S3, which are proposed parts. A form or template the buyer asks for stays a part (kind form, attachment or table, "
        "from its P label) and the requirements it records are answered in it: send it as a part of its own, take it out of returned_as, "
        "and remove the proposed parts"]
    b = one_part(returned_as=[returned_naming("S1")])
    assert check_structure(b, FOUND) == []
    assert check_structure(with_proposed("Risk register", returned_as=[returned_naming("S3")]), None) != []  # no P label: refused for another reason


@pytest.mark.parametrize("kind", ["form", "attachment", "table"])
def test_a_proposed_form_attachment_or_table_may_be_titled_as_a_heading_of_the_buyers_documents(kind):
    a = with_proposed("Section 6 Vendor Requirements")
    a["parts"][-1].update(kind=kind, purpose="the buyer's summary form, answered in it")
    assert check_structure(a, FOUND, HEADINGS) == []


def test_a_proposed_section_titled_as_a_heading_is_still_refused():
    a = with_proposed("Appendix A. Bidder Response Summary")
    heads = [{"ref": "H9", "title": "Appendix A. Bidder Response Summary"}]
    assert check_structure(a, FOUND, heads) == [heading_problem("S3", "Appendix A. Bidder Response Summary", "H9", "Appendix A. Bidder Response Summary")]
    a["parts"][-1].update(kind="attachment", purpose="the buyer's summary form, answered in it")
    assert check_structure(a, FOUND, heads) == []


def test_returned_as_with_a_label_that_is_not_a_p_label_is_refused():
    a = one_part(returned_as=[{**returned_naming("S1"), "label": "H7"}])
    assert "returned_as entry 1: label 'H7' is not a P label you were given; use one of P1, P2" in check_structure(a, FOUND)
