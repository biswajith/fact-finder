"""The CHECK line format (extract/check.py): lenient parsing, then the checks against the units a line cites."""

from kit import doc  # noqa: F401

from fact_extractor.extract.check import CHECK_TASK, parse_check, parse_ids_and_note, split_fields
from fact_extractor.eval.score import _flags_of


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


def test_an_end_line_with_a_stray_code_and_a_pipe_inside_the_wording_are_put_right(doc):
    got = lines(doc, "Q|Proposals due|2027-03-03 17:00 ET|p1.3,p3.2|", "S|END|1")
    assert len(got) == 1 and got[0].text == "Proposals due: 2027-03-03 17:00 ET" and got[0].problems == ()
    assert split_fields("S|END|1") == ["END", "1"]
    assert parse_ids_and_note(["R", "a", "p1.2,p1.3", "unclear"]) == (["p1.2", "p1.3"], "unclear")


def test_flags_written_into_the_ids_field_move_to_the_note(doc):
    assert parse_ids_and_note(["C", "Vendor must provide 24/7 support", "p2.2,risk", ""]) == (["p2.2"], "risk")
    got = lines(doc, "Q|Vendor must provide 24/7 support|p2.2,Mandatory|unclear", "END|1")
    assert got[0].ids == ("p2.2",) and got[0].problems == () and got[0].note == "unclear, mandatory"


def test_the_post_award_flag_is_kept_in_the_note(doc):
    got = lines(doc, "Q|Vendor must provide 24/7 support|p2.2|mandatory, post-award", "END|1")
    assert got[0].problems == () and _flags_of(got[0].note) == ["mandatory", "post-award"]


def test_the_task_asks_for_the_line_format_and_an_end_line():
    assert "Q|side 1 vs side 2, in under 30 words|ID of side 1,ID of side 2|" in CHECK_TASK
    assert CHECK_TASK.endswith("If there is none, write only: END|0")
