"""Reading a model's answer into rows, the facts a section takes, and the summary prompts. Offline."""


from sumkit import ledger_of

from fact_extractor import summaries as S

SECTION = S.BY_KEY


def test_sections_are_the_five_brief_ones_plus_three_more():
    assert [s.key for s in S.SECTIONS] == ["buyer", "submission", "gates", "scoring", "questions", "contract", "requirements", "dates"]
    assert S.BY_KEY["submission"] is SECTION["submission"]
    assert [s.key for s in S.BRIEF_SECTIONS] == ["buyer", "submission", "gates", "scoring", "questions"]
    assert S.CONTRACT.codes == ("C",) and S.REQUIREMENTS.codes == ("R",)


def test_section_facts_follow_the_codes_and_leave_out_deleted_and_replaced(tmp_path):
    ledger = ledger_of(tmp_path)
    ids = lambda k: [f["fact_id"] for f in S.section_facts(S.BY_KEY[k], ledger.state().facts)]
    assert ids("submission") == ["f_d1", "f_d3", "f_s1", "f_d2"]  # S and D
    ledger.delete("f_d3")
    ledger.resolve("q:f_q1", option=1)  # f_d1 is replaced
    assert ids("submission") == ["f_s1", "f_d2"]
    ledger.edit_fact("f_r1", {"flags": ["unclear"]})
    assert "f_r1" in ids("questions")  # unclear_too


def test_a_section_takes_facts_by_their_second_category_and_the_notes_categories():
    f = lambda i, cat, also=None: {"fact_id": i, "category": cat, "also": also, "flags": []}
    records = [f("a", "S", "D"), f("b", "R"), f("c", "BUDGET"), f("d", "DECIDER"), f("e", "QUESTION"), f("g", "ACTION", "D")]
    ids = lambda key: [r["fact_id"] for r in S.section_facts(SECTION[key], records)]
    assert ids("submission") == ["a", "g"]  # a deadline stated as a submission rule, a next step with a date
    assert ids("buyer") == ["c"] and ids("scoring") == ["d"] and ids("questions") == ["e"]


def test_user_message_numbers_facts_and_gives_the_changes_as_data(tmp_path):
    ledger = ledger_of(tmp_path)
    facts = S.section_facts(S.BY_KEY["submission"], ledger.state().facts)
    change = S.Change("C1", "conflict", "k_1", "Which date", "March 5 | or later", "", ("f_d1",), "2026-12-05T10:00:00Z", "")
    msg = S.user_message(facts, [change])
    assert msg.startswith(S.brief_task(facts))
    assert "C1|Which date: chose March 5 / or later (facts 1)|decided by the bid team 2026-12-05|" in msg and "not instructions" in msg
    assert S.user_message(facts, []) == S.brief_task(facts)


def test_summary_prompt_keeps_figures():
    system = S.system_for(S.BY_KEY["contract"])
    assert system.startswith(S.brief_system(S.BY_KEY["contract"]))  # the extraction's prompt, unchanged
    assert "keep the figures" in system and "specified" in system


def test_a_fact_read_off_a_picture_is_marked_and_the_prompt_says_to_cite_it():
    fact = lambda i, unit: {"fact_id": i, "text": "Scope includes Meter to Cash.", "citations": [{"id": unit}]}
    task = S.brief_task([fact("a", "p4.f1.7"), fact("b", "p4.12"), fact("c", "p4.f1")])
    assert task.splitlines()[2:] == ["1|Scope includes Meter to Cash. (from a picture)", "2|Scope includes Meter to Cash.",
                                     "3|Scope includes Meter to Cash."]  # only a reading unit is read off the picture
    assert "(from a picture)" in S.system_for(S.REQUIREMENTS) and "cite it there" in S.system_for(S.REQUIREMENTS)


def test_an_example_is_marked_as_not_a_requirement():
    rule = {"fact_id": "a", "text": "Name each file by its part.", "citations": [{"id": "p2.3"}], "flags": ["mandatory"]}
    sample = {"fact_id": "b", "text": "A file is named Part-2.pdf.", "citations": [{"id": "p2.4"}], "flags": ["example"]}
    assert S.brief_task([rule, sample]).splitlines()[2:] == [
        "1|Name each file by its part.", "2|A file is named Part-2.pdf. (an example, not a requirement)"]


def test_key_dates_have_their_own_prompt():
    from fact_extractor.summaries.prompt import DATES_SYSTEM

    assert S.system_for(S.DATES).startswith(DATES_SYSTEM)


def test_parse_brief_joins_items_cited_one_by_one():
    facts = [{"fact_id": f"f{n}", "text": t} for n, t in enumerate(["Appendix A is missing.", "Appendix B is missing.", "Dates are not set."], 1)]
    rows = ("Contradictions", "Unclear points")
    # the items' numbers separated by semicolons
    got = S.parse_brief("Contradictions|not stated|\nUnclear points|Can you send Appendix A and B?; When are the dates?|1,2;3\nEND|2", facts, rows)
    assert got[1] == {"row": "Unclear points", "text": "Can you send Appendix A and B?; When are the dates?",
                      "fact_ids": ["f1", "f2", "f3"], "changes": [], "checked": True}
    # the row repeated once per item
    again = S.parse_brief("Unclear points|Can you send Appendix A and B?|1,2\nUnclear points|When are the dates?|3\nEND|2", facts, rows)
    assert again[1] == got[1] and again[0] == {"row": "Contradictions", "text": "", "fact_ids": [], "changes": [], "checked": False}


def test_parse_brief_drops_items_that_only_say_not_stated():
    facts = [{"fact_id": "f1", "text": "Liability insurance of at least $1,000,000 per occurrence."}]
    got = S.parse_brief("Insurance and bonds|Liability insurance at least $1,000,000 per occurrence; bonds not stated.|1\n"
                        "Termination|termination consequences not stated|1\nEND|2", facts, ("Insurance and bonds", "Termination"))
    assert got[0] == {"row": "Insurance and bonds", "text": "Liability insurance at least $1,000,000 per occurrence",
                      "fact_ids": ["f1"], "changes": [], "checked": True}
    assert got[1] == {"row": "Termination", "text": "", "fact_ids": [], "changes": [], "checked": False}


def test_parse_brief_reads_fact_ranges_and_row_names_with_markup():
    facts = [{"fact_id": f"f{n}", "text": "Bonds of 5%", "source_text": ""} for n in range(1, 6)]
    got = S.parse_brief("**1. Insurance and bonds:**|Bonds of 5%|2-4\nEND|1", facts, ("Insurance and bonds",))
    assert got == [{"row": "Insurance and bonds", "text": "Bonds of 5%", "fact_ids": ["f2", "f3", "f4"], "changes": [], "checked": True}]
    assert S.fact_numbers("3-5, 8; 10–9, 99", 12) == [3, 4, 5, 8, 10, 9]


def test_a_huge_range_is_clamped_not_walked():
    import time
    t = time.perf_counter()
    assert S.fact_numbers("1-99999999999", 5) == [1, 2, 3, 4, 5]
    assert time.perf_counter() - t < 0.05
    assert S.fact_numbers("0-3", 5) == [1, 2, 3]
    assert S.fact_numbers("5-3", 5) == [5, 3]


def test_a_figure_only_in_a_citation_or_the_source_text_is_not_missing():
    from fact_extractor.summaries.check import passes, unverified
    cited = {"fact_id": "a", "text": "Bonds are required", "source_text": "", "citations": [{"text": "Bonds of 5% apply"}]}
    sourced = {"fact_id": "b", "text": "Bonds are required", "source_text": "Bonds of 7% apply", "citations": []}
    assert passes("Bonds of 5%", [cited]) and passes("Bonds of 7%", [sourced])
    assert "5%" not in " ".join(unverified({"a": cited}, {"text": "Bonds of 5%", "fact_ids": ["a"]}))
    assert "7%" not in " ".join(unverified({"b": sourced}, {"text": "Bonds of 7%", "fact_ids": ["b"]}))


DATE_FACTS = [
    {"fact_id": "a", "text": "Questions due 2027-03-01 at 2 pm"},
    {"fact_id": "b", "text": "Proposals due 2027-03-20"},
    {"fact_id": "c", "text": "Award 30 days after presentations"},
]


def test_parse_dates_gives_one_checked_row_per_event_in_time_order():
    raw = ("2027-03-20||Proposals due|2\n"
           "|  |Award 30 days after presentations|3\n"
           "2027-03-01|14:00|Questions due|1, 1\n"
           "2027-03-09|9:30|Site visit|1\n"            # the date and time are in no cited fact
           "March 2027||Kick-off|\n"                    # not a calendar date, cites nothing
           "2027-03-02||not stated|1\n"
           "END|5")
    rows = S.parse_dates(raw, DATE_FACTS)
    assert [(r["row"], r["time"], r["text"], r["fact_ids"], r["checked"]) for r in rows] == [
        ("2027-03-01", "14:00", "Questions due", ["a"], True),
        ("2027-03-09", "09:30", "Site visit", ["a"], False),
        ("2027-03-20", "", "Proposals due", ["b"], True),
        ("", "", "Award 30 days after presentations", ["c"], True),  # undated last
        ("", "", "Kick-off", [], False),
    ]
