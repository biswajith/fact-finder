"""The CHECK line format (extract/check.py): lenient parsing, then the checks against the units a line cites."""

from fact_extractor.extract.check import CHECK_TASK, Side, parse_check, parse_ids_and_note, split_fields


def lines(doc, *raw):
    return parse_check("\n".join(raw), doc.anchors)


def test_a_q_line_that_cites_known_units_is_kept_and_checked(doc):
    got = lines(doc,
                "Q|Due date differs|p1.3,p3.2",
                "Q|Pre-bid meeting 2027-02-11 vs 2027-02-10|p1.4|",
                "Q|Thing|p9.1|",
                "Q|a|b|c|d|e",
                "Q|Due 2027-03-03 vs 2027-03-05|p1.3,p3.2|",
                "END|5")
    assert [g.ids for g in got] == [("p1.3", "p3.2"), ("p1.4",), ("p1.3", "p3.2")]  # unknown IDs and no IDs are dropped
    assert got[0].problems == ()  # a missing empty note at the end is accepted
    assert "2027-02-11" in got[1].problems[0]  # a figure that is not in the cited unit
    assert got[2].problems == ()


def test_other_codes_and_a_fence_are_ignored_and_nothing_after_end_is_read(doc):
    got = lines(doc, "```", "R|500 concurrent users|p2.1|", "Q|Due date differs|p1.3,p3.2|", "END|1", "Q|late line|p1.3,p3.2|")
    assert [g.text for g in got] == ["Due date differs"]


def test_format_faults_mark_the_line_for_review(doc):
    got = lines(doc, "Q|a|p1.3,p3.2|x|extra|more", "Q||p1.3,p3.2|")
    assert any("expected 4 fields" in p for p in got[0].problems)
    assert got[1].problems == ("empty fact",)


def test_missing_end_still_gives_the_lines(doc):
    assert len(lines(doc, "Q|Due 2027-03-03 vs 2027-03-05|p1.3,p3.2|")) == 1


def test_an_end_line_with_a_stray_code_is_put_right(doc):
    got = lines(doc, "Q|Proposals due|p1.3,p3.2|", "S|END|1")
    assert len(got) == 1 and got[0].problems == ()
    assert split_fields("S|END|1") == ["END", "1"]
    assert parse_ids_and_note(["R", "a", "p1.2,p1.3", "unclear"]) == (["p1.2", "p1.3"], "unclear")


def test_flags_written_into_the_ids_field_move_to_the_note(doc):
    assert parse_ids_and_note(["C", "Vendor must provide 24/7 support", "p2.2,risk", ""]) == (["p2.2"], "risk")
    got = lines(doc, "Q|Vendor must provide 24/7 support|p2.2,Mandatory|unclear", "END|1")
    assert got[0].ids == ("p2.2",) and got[0].problems == () and got[0].note == "unclear, mandatory"


def test_the_post_award_flag_is_kept_in_the_note(doc):
    got = lines(doc, "Q|Vendor must provide 24/7 support|p2.2|mandatory, post-award", "END|1")
    assert got[0].problems == () and got[0].note == "mandatory, post-award"


def test_the_task_asks_for_the_line_format_and_an_end_line():
    assert "Q|what disagrees, in under 30 words|side 1 in under 15 words|IDs of side 1|side 2 in under 15 words|IDs of side 2|" in CHECK_TASK
    assert CHECK_TASK.endswith("If there is none, write only: END|0")


# --- sides ---------------------------------------------------------------------------------


def test_a_line_with_sides_gives_each_side_its_words_and_units(doc):
    (g,) = lines(doc, "Q|The due date is given twice|Due March 3, 2027|p1.3|Due March 5, 2027|p3.2,p3.1|", "END|1")
    assert g.text == "The due date is given twice" and g.problems == () and g.note == ""
    assert g.sides == (Side("Due March 3, 2027", ("p1.3",)), Side("Due March 5, 2027", ("p3.2", "p3.1")))
    assert g.ids == ("p1.3", "p3.2", "p3.1")  # every unit of every side, in the order given


def test_a_line_with_three_sides_and_the_slips_the_model_makes(doc):
    got = lines(doc, "Q|Three ways|a|[p1.3]|b|p3.2, Mandatory|c|p3.1", "END|1")  # no closing |, brackets, a stray flag
    (g,) = got
    assert [s.ids for s in g.sides] == [("p1.3",), ("p3.2",), ("p3.1",)] and g.problems == ()


def test_an_older_line_has_no_sides_and_keeps_its_ids(doc):
    (g,) = lines(doc, "Q|Due date differs|p1.3,p3.2|", "END|1")
    assert g.sides == () and g.ids == ("p1.3", "p3.2") and g.problems == ()


def test_a_line_with_sides_is_marked_for_review_for_each_fault(doc):
    one, none, unknown, empty, odd, figure, wording = lines(
        doc,
        "Q|Due twice|Due March 3|p1.3|",  # one side
        "Q|Due twice|Due March 3|p1.3|Due March 5||",  # a side with no IDs (and its IDs field missing)
        "Q|Due twice|Due March 3|p1.3|Due March 5|p3.2,p9.9|",  # an ID not in the document
        "Q|Due twice||p1.3|Due March 5|p3.2|",  # a side with no words
        "Q|Due twice|Due March 3|p1.3|Due March 5|p3.2|extra",  # a dangling field
        "Q|Due twice|Due March 3|p1.3|Due March 9|p3.2|",  # a figure that is not in the units it cites
        "Q|Due 2027-03-03 or 2027-03-05|Due March 3|p1.3|Due March 5|p3.2|",
    )
    assert "fewer than 2 sides" in one.problems
    assert "side 2: no IDs" in none.problems
    assert "side 2: unknown IDs p9.9" in unknown.problems and unknown.sides[1].ids == ("p3.2",)
    assert "side 1: no words" in empty.problems
    assert any("pairs" in p for p in odd.problems)
    assert any(p.startswith("side 2: numbers not in the cited text") and "9" in p for p in figure.problems)
    assert wording.problems == ()  # the summary's figures are in the units of both sides


def test_a_line_whose_sides_cite_nothing_in_the_document_is_dropped(doc):
    assert lines(doc, "Q|Due twice|Due March 3|p9.1|Due March 5|p9.2|", "END|1") == []
