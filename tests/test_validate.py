from fact_extractor.models import CallSpec
from fact_extractor.validate import check_output

SPEC = CallSpec("C", ("D", "S", "Q"), "TASK C")


def test_checks(doc):
    out = check_output(
        [
            "D|Proposals due 2027-03-03 17:00 ET|p1.3|",
            "D|Pre-bid meeting 2027-02-11|p1.4|",
            "D|Thing|p9.1|",
            "D|a|b|c|d|e",
            "R|500 concurrent users|p2.1|",
            "Q|Due date differs|p1.3,p3.2",
            "END|6",
        ],
        SPEC, doc,
    )
    ok = [c.ok for c in out.checked]
    assert ok == [True, False, False, False, True, True]
    assert "2027-02-11" in out.checked[1].reasons[0]
    assert "p9.1" in out.checked[2].reasons[0]
    assert out.checked[4].log  # wrong code for the call is kept and logged
    assert out.end_count == 6


def test_missing_end_means_cut(doc):
    assert check_output(["D|Proposals due 2027-03-03|p1.3|"], SPEC, doc).end_count is None


def test_parse_fixes_end_with_code_and_pipe_in_fact(doc):
    from fact_extractor.validate import parse_line

    out = check_output(["D|Proposals due|2027-03-03 17:00 ET|p1.3|", "S|END|1"], SPEC, doc)
    assert out.end_count == 1
    assert out.checked[0].ok and out.checked[0].line.fact == "Proposals due: 2027-03-03 17:00 ET"
    assert parse_line("R|a|p1.2,p1.3|unclear").ids == ["p1.2", "p1.3"]


def test_flags_in_ids_field_move_to_note(doc):
    from fact_extractor.validate import parse_line

    line = parse_line("C|Vendor must provide 24/7 support|p2.2,risk|")
    assert line.ids == ["p2.2"] and line.note == "risk"
    assert check_output(["C|Vendor must provide 24/7 support|p2.2,Mandatory|unclear", "END|1"], SPEC, doc).checked[0].ok


def test_post_award_flag_is_kept(doc):
    from fact_extractor.score import _flags_of

    out = check_output(["C|Vendor must provide 24/7 support|p2.2|mandatory, post-award", "END|1"], SPEC, doc)
    assert out.checked[0].ok and _flags_of(out.checked[0].line.note) == ["mandatory", "post-award"]
