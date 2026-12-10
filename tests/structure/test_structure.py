"""structure/: the map of a document (sections, lists, tables) from its units alone. Plain data, no model."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fixtures" / "golden"))
import load  # noqa: E402

from fact_extractor.bid.manifest import Bid  # noqa: E402
from fact_extractor.domain.units import Unit  # noqa: E402
from fact_extractor.store import Layout  # noqa: E402
from fact_extractor.store.documents import tagged_from_rows  # noqa: E402
from fact_extractor.structure import bid_maps, build_map, describe  # noqa: E402
from fact_extractor.structure.document_map import split_number  # noqa: E402
from fact_extractor.structure.lists import marker_of  # noqa: E402

GOLDEN = Path(load.GOLDEN) / "runs"


def unit(uid, kind, text="x", page=None):
    return Unit(uid, kind, text, page or int(uid[1:].split(".")[0]), "", "")


def head(uid, text):
    return unit(uid, "heading", text)


def sent(uid):
    return unit(uid, "sentence", "A sentence.")


def item(uid, text):
    return unit(uid, "list_item", text)


def row(uid, text):
    return unit(uid, "table_row", text)


def only_section(units, number=None):
    sections = build_map(units).sections
    return sections[0] if number is None else next(s for s in sections if s.number == number)


def test_numbered_sections_nest_by_number():
    m = build_map([sent("p1.1"), head("p1.h1", "3. Scope"), sent("p1.2"), head("p1.h2", "3.1 Training"), sent("p2.1"),
                   head("p2.h1", "3.17. Proposal Format"), sent("p2.2"), sent("p2.3"), head("p3.h1", "4.2.1 Deep")])
    lead, three, one, seventeen, deep = m.sections
    assert (lead.heading, lead.level, lead.units) == ("", 0, ("p1.1",))
    assert (three.number, three.title, three.level, three.parent) == ("3", "Scope", 1, "")
    assert (one.number, one.level, one.parent) == ("3.1", 2, "p1.h1")
    assert (seventeen.number, seventeen.title, seventeen.parent) == ("3.17", "Proposal Format", "p1.h1")
    assert seventeen.units == ("p2.h1", "p2.2", "p2.3") and (seventeen.first_page, seventeen.last_page) == (2, 2)
    assert (deep.level, deep.parent) == (3, "")  # no "4" or "4.2" heading to sit under


def test_a_section_spans_pages():
    s = only_section([head("p1.h1", "1. A"), sent("p1.1"), sent("p2.1"), sent("p3.1")])
    assert (s.first_page, s.last_page) == (1, 3)


def test_document_with_no_headings_is_one_section():
    m = build_map([sent("p1.1"), sent("p1.2"), sent("p2.1")])
    assert len(m.sections) == 1
    s = m.sections[0]
    assert (s.heading, s.number, s.title, s.level, s.units) == ("", "", "", 0, ("p1.1", "p1.2", "p2.1"))
    assert s.description == "3 sentences"


def test_empty_document_has_no_sections():
    assert build_map([]).sections == ()


def test_heading_with_no_number_is_level_one():
    m = build_map([head("p1.h1", "3. Scope"), head("p1.h2", "Attachment B. Price form"), head("p1.h3", "C-1 More with less")])
    assert [(s.number, s.title, s.level, s.parent) for s in m.sections] == [
        ("3", "Scope", 1, ""), ("", "Attachment B. Price form", 1, ""), ("", "C-1 More with less", 1, "")]


@pytest.mark.parametrize("text,expected", [
    ("3.17. Proposal Format", ("3.17", "Proposal Format")), ("5.3 Volume 1: Technical", ("5.3", "Volume 1: Technical")),
    ("7. Evaluation", ("7", "Evaluation")), ("Contents", ("", "Contents")), ("2024", ("", "2024")),
])
def test_split_number(text, expected):
    assert split_number(text) == expected


def test_list_with_lead_in_and_sentences_under_items():
    s = only_section([head("p1.h1", "1. Format"), sent("p1.1"), item("p1.2", "1. Cover"), sent("p1.3"), sent("p1.4"),
                      item("p1.5", "2. Approach"), item("p1.6", "3. Price"), sent("p1.7")])
    (block,) = s.lists
    assert block.lead_in == ("p1.1",)
    assert [(i.id, i.marker, i.sentences) for i in block.items] == [
        ("p1.2", "1.", ("p1.3", "p1.4")), ("p1.5", "2.", ()), ("p1.6", "3.", ("p1.7",))]
    assert s.description == "a list of 3 items, 1 sentence"


def test_page_break_picture_reading_and_table_row_do_not_break_a_list():
    s = only_section([head("p1.h1", "1. Format"), item("p1.1", "(a) one"), unit("p1.f1", "picture"), unit("p1.f1.1", "reading"),
                      item("p2.1", "(b) two"), row("p2.t1r1", "A: 1 | B: 2"), item("p2.2", "(c) three")])
    assert len(s.lists) == 1 and [i.marker for i in s.lists[0].items] == ["(a)", "(b)", "(c)"]


def test_heading_ends_a_list():
    m = build_map([head("p1.h1", "1. A"), item("p1.1", "1. x"), item("p1.2", "2. y"), head("p1.h2", "2. B"), item("p1.3", "3. z")])
    assert [len(s.lists[0].items) for s in m.sections] == [2, 1]


def test_two_lists_with_different_markers_in_one_section():
    s = only_section([head("p1.h1", "1. A"), item("p1.1", "1. x"), sent("p1.2"), item("p1.3", "2. y"), item("p1.4", "(a) p"),
                      item("p1.5", "(b) q"), sent("p1.6")])
    first, second = s.lists
    assert [i.id for i in first.items] == ["p1.1", "p1.3"] and first.items[0].sentences == ("p1.2",)
    assert second.lead_in == () and [(i.id, i.sentences) for i in second.items] == [("p1.4", ()), ("p1.5", ("p1.6",))]
    assert s.description == "a list of 2 items, a list of 2 items"


def test_list_without_markers_is_bullets_or_none():
    s = only_section([head("p1.h1", "1. A"), item("p1.1", "• one"), item("p1.2", "• two"), sent("p1.3")])
    assert [i.marker for i in s.lists[0].items] == ["•", "•"]
    s = only_section([item("p1.1", "one"), item("p1.2", "two")])
    assert [i.marker for i in s.lists[0].items] == ["", ""] and len(s.lists) == 1


@pytest.mark.parametrize("text,marker", [
    ("1. a", "1."), ("10) a", "10)"), ("(a) a", "(a)"), ("a. x", "a."), ("A. x", "A."), ("i. x", "i."), ("(iv) x", "(iv)"),
    ("iv. x", "iv."), ("• x", "•"), ("- x", "-"), ("(1) x", "(1)"), ("Plain text", ""), ("RFP. text", ""), ("-5 degrees", ""),
])
def test_marker_of(text, marker):
    assert marker_of(text) == marker


def test_a_lone_i_continues_a_letter_list_but_starts_a_roman_one():
    letters = [item(f"p1.{n}", f"{c}. x") for n, c in enumerate("ghi", 1)]
    assert len(only_section(letters).lists) == 1
    roman = [item("p1.1", "i. x"), item("p1.2", "ii. x"), item("p1.3", "iii. x")]
    assert len(only_section(roman).lists) == 1
    mixed = [item("p1.1", "a. x"), item("p1.2", "i. x")]  # `i.` after `a.` is a letter: still one list
    assert len(only_section(mixed).lists) == 1


def test_table_split_across_two_pages_with_the_same_columns_is_one_table():
    m = build_map([head("p1.h1", "1. Prices"), row("p1.t1r1", "Line: B-1 | Item: a | Price: 1"), row("p1.t1r2", "Line: B-2 | Item: b | Price: 2"),
                   row("p2.t1r1", "Line: B-3 | Item: c | Price: 3"), head("p2.h1", "2. Next")])
    (table,) = m.tables
    assert table.rows == ("p1.t1r1", "p1.t1r2", "p2.t1r1") and table.section == "p1.h1"
    assert table.columns == ("Line", "Item", "Price")
    assert m.sections[0].description == "a table of 3 rows"


def test_tables_with_other_columns_or_on_the_same_page_stay_apart():
    m = build_map([row("p1.t1r1", "A: 1 | B: 2"), row("p1.t2r1", "A: 3 | B: 4"), row("p2.t1r1", "C: 5 | D: 6")])
    assert [t.rows for t in m.tables] == [("p1.t1r1",), ("p1.t2r1",), ("p2.t1r1",)]
    gap = build_map([row("p1.t1r1", "A: 1 | B: 2"), row("p3.t1r1", "A: 3 | B: 4")])
    assert len(gap.tables) == 2  # page 2 lies between them


def test_a_continuing_row_may_leave_out_a_last_cell():
    m = build_map([row("p1.t1r1", "ID: 1 | Name: a | Note: n"), row("p2.t1r1", "ID: 2 | Name: b")])
    assert len(m.tables) == 1 and m.tables[0].columns == ("ID", "Name", "Note")


def test_tables_with_no_labels_are_not_joined():
    m = build_map([row("p1.t1r1", "one | two"), row("p2.t1r1", "three | four")])
    assert len(m.tables) == 2


def test_descriptions():
    lists = only_section([item("p1.1", "1. a")]).lists
    assert describe(0, (), ()) == "empty"
    assert describe(4, (), ()) == "4 sentences" and describe(1, (), ()) == "1 sentence"
    assert describe(0, lists, ()) == "a list of 1 item"
    m = build_map([row("p1.t1r1", "A: 1"), row("p1.t1r2", "A: 2")])
    assert describe(3, lists, m.tables) == "a list of 1 item, a table of 2 rows, 3 sentences"


def test_section_with_only_a_table_names_the_section_the_table_starts_in():
    m = build_map([head("p1.h1", "1. A"), sent("p1.1"), head("p1.h2", "2. B"), row("p1.t1r1", "A: 1"), row("p1.t1r2", "A: 2")])
    assert [s.description for s in m.sections] == ["1 sentence", "a table of 2 rows"]
    assert m.tables[0].section == "p1.h2"


def msent(uid, text):
    return unit(uid, "sentence", text)


def test_a_run_of_marker_led_sentences_is_a_list():
    s = only_section([head("p1.h1", "5.5 Cover Letter"), msent("p1.1", "It must:"), msent("p1.2", "(a) identify the RFP;"),
                      msent("p1.3", "(b) acknowledge addenda;"), msent("p1.4", "A plain line."), msent("p1.5", "(c) confirm.")])
    (block,) = s.lists
    assert block.lead_in == ("p1.1",)
    assert [(i.id, i.marker, i.sentences) for i in block.items] == [
        ("p1.2", "(a)", ()), ("p1.3", "(b)", ("p1.4",)), ("p1.5", "(c)", ())]
    assert s.description == "a list of 3 items, 1 sentence"


def test_a_lone_marker_led_sentence_is_not_a_list():
    s = only_section([head("p1.h1", "1. A"), msent("p1.1", "1. Introduction"), msent("p1.2", "Plain."), msent("p1.3", "(a) alone.")])
    assert s.lists == () and s.description == "3 sentences"


def test_marker_led_sentences_out_of_sequence_are_not_a_list():
    s = only_section([msent("p1.1", "(a) one"), msent("p1.2", "(c) three"), msent("p1.3", "1. x"), msent("p1.4", "3. z")])
    assert s.lists == ()


def test_roman_marker_led_sentences_count_in_sequence():
    s = only_section([msent("p1.1", "i. one"), msent("p1.2", "ii. two"), msent("p1.3", "iii. three")])
    assert len(s.lists[0].items) == 3


def test_capital_roman_and_double_letter_markers_count_in_sequence():
    s = only_section([msent("p1.1", "(I) one"), msent("p1.2", "(II) two"), msent("p1.3", "(III) three")])
    assert len(s.lists[0].items) == 3
    s = only_section([msent("p1.1", "(z) one"), msent("p1.2", "(aa) two"), msent("p1.3", "(ab) three")])
    assert len(s.lists[0].items) == 3


def test_list_items_and_marker_led_sentences_of_one_scheme_form_one_list():
    s = only_section([item("p1.1", "(a) one"), msent("p1.2", "(b) two"), item("p1.3", "(c) three")])
    assert [i.id for i in s.lists[0].items] == ["p1.1", "p1.2", "p1.3"] and len(s.lists) == 1


def durham_units():
    (path,) = GOLDEN.glob("_docs/RFP24_*/*/units.json")
    tagged = tagged_from_rows(json.loads(path.read_text(encoding="utf-8")), "durham")
    return list(tagged.anchors.values()) if tagged is not None else []


def test_durham_proposal_format_is_one_list_of_ten():
    s = only_section(durham_units(), "3.17")
    (block,) = s.lists
    assert block.lead_in == ("p13.28",)
    assert [i.marker for i in block.items] == [f"{n}." for n in range(1, 11)]
    assert block.items[1].id == "p14.3" and len(block.items[1].sentences) == 5
    assert s.description == "a list of 10 items, 1 sentence"


def test_bid_maps_has_a_map_for_each_read_document(tmp_path):
    bid = Bid(Layout(load.new_runs_copy(tmp_path)), "durham")
    maps = bid_maps(bid)
    read = {d.no for d in bid.manifest().documents if d.result}
    assert set(maps) == read and len(read) == 3
    assert any(s.number == "3.17" for m in maps.values() for s in m.sections)
