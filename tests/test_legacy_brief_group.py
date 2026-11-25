"""The pieces kept for the bid-level GROUP (legacy_group.py) and the section summaries (legacy_brief.py)."""

from fact_extractor import legacy_brief as units
from fact_extractor import legacy_group

SECTION = {sec.key: sec for sec in units.SECTIONS}


def test_parse_brief_joins_items_cited_one_by_one():
    facts = [{"fact_id": f"f{n}", "text": t} for n, t in enumerate(["Appendix A is missing.", "Appendix B is missing.", "Dates are not set."], 1)]
    rows = ("Contradictions", "Unclear points")
    # the items' numbers separated by semicolons
    got = units.parse_brief("Contradictions|not stated|\nUnclear points|Can you send Appendix A and B?; When are the dates?|1,2;3\nEND|2", facts, rows)
    assert got[1] == {"row": "Unclear points", "text": "Can you send Appendix A and B?; When are the dates?",
                      "fact_ids": ["f1", "f2", "f3"], "checked": True}
    # the row repeated once per item
    again = units.parse_brief("Unclear points|Can you send Appendix A and B?|1,2\nUnclear points|When are the dates?|3\nEND|2", facts, rows)
    assert again[1] == got[1] and again[0] == {"row": "Contradictions", "text": "", "fact_ids": [], "checked": False}


def test_parse_brief_drops_items_that_only_say_not_stated():
    facts = [{"fact_id": "f1", "text": "Liability insurance of at least $1,000,000 per occurrence."}]
    got = units.parse_brief("Insurance and bonds|Liability insurance at least $1,000,000 per occurrence; bonds not stated.|1\n"
                            "Termination|termination consequences not stated|1\nEND|2", facts, ("Insurance and bonds", "Termination"))
    assert got[0] == {"row": "Insurance and bonds", "text": "Liability insurance at least $1,000,000 per occurrence",
                      "fact_ids": ["f1"], "checked": True}
    assert got[1] == {"row": "Termination", "text": "", "fact_ids": [], "checked": False}


def test_parse_groups_keeps_a_line_in_one_group():
    got = legacy_group.parse_groups("SAME|1,2\nLIST|Modules in scope|3, 4,5,9\nLIST||6,7\nSAME|2,8\nnoise\nSAME|6,7\nEND|4", 8)
    assert got == [("same", "", [1, 2]), ("list", "Modules in scope", [3, 4, 5]), ("same", "", [6, 7])]


def test_a_section_takes_facts_by_their_second_category_and_the_notes_categories():
    f = lambda i, cat, also=None: {"fact_id": i, "category": cat, "also": also, "flags": []}
    records = [f("a", "S", "D"), f("b", "R"), f("c", "BUDGET"), f("d", "DECIDER"), f("e", "QUESTION"), f("g", "ACTION", "D")]
    ids = lambda key: [r["fact_id"] for r in units.section_facts(SECTION[key], records)]
    assert ids("submission") == ["a", "g"]  # a deadline stated as a submission rule, a next step with a date
    assert ids("buyer") == ["c"] and ids("scoring") == ["d"] and ids("questions") == ["e"]


def test_parse_brief_reads_fact_ranges_and_row_names_with_markup():
    facts = [{"fact_id": f"f{n}", "text": "Bonds of 5%", "source_text": ""} for n in range(1, 6)]
    got = units.parse_brief("**1. Insurance and bonds:**|Bonds of 5%|2-4\nEND|1", facts, ("Insurance and bonds",))
    assert got == [{"row": "Insurance and bonds", "text": "Bonds of 5%", "fact_ids": ["f2", "f3", "f4"], "checked": True}]
    assert units.fact_numbers("3-5, 8; 10–9, 99", 12) == [3, 4, 5, 8, 10, 9]


def test_a_group_never_removes_a_fact_and_a_same_group_with_other_numbers_is_kept_as_a_list():
    def rec(fid, text):
        return {"fact_id": fid, "text": text, "category": "R", "group_id": "x", "group_kind": "x", "group_title": "x"}

    a, b, c, d, e = (rec("f1", "Support 500 concurrent users"), rec("f2", "Keep data for 7 years"),
                     rec("f3", "Send questions by email"), rec("f4", "Keep proposals to 50 pages"), rec("f5", "Alone"))
    records = [a, b, c, d, e]
    legacy_group.apply_groups(records, [("list", "Capacity and retention", [a, b]), ("same", "", [c, d])], "doc")
    assert len(records) == 5  # grouping removes nothing
    assert a["group_id"] == b["group_id"] != "" and a["group_kind"] == "list" and a["group_title"] == "Capacity and retention"
    # "Same" with different numbers is not the same point: kept visible, as a list.
    assert c["group_id"] == d["group_id"] and c["group_kind"] == "list" and c["group_title"] == "Related statements"
    assert e["group_id"] == e["group_kind"] == e["group_title"] == ""  # every fact is reset first
