"""STATE (extract/state.py): the statement of a unit, and the rules that decide whether a fact shows it."""

from kit import RFP, run, scripted, tag_pages

from fact_extractor import playbooks
from fact_extractor.extract import state
from fact_extractor.read import Page, Paragraph


def test_state_task_names_the_document_the_way_the_playbook_does():
    task = state.state_task(["p1.1", "p1.2"], RFP)
    assert task.startswith("TASK STATE\nWrite exactly one line for each of these 2 units") and "the RFP" in task
    other = state.state_task(["p1.1"], playbooks.load("call-transcript"))
    assert "the RFP" not in other and "the document" in other


def test_parse_statements_drops_no_point_lines_and_what_is_not_a_statement():
    ids = ["p1.1", "p1.2", "p1.3", "p1.4"]
    assert state.parse_statements("p1.1|Provide a bond|\np1.2|-\np1.3|\nnoise\nEND|3", ids, RFP).statements == {"p1.1": "Provide a bond"}
    assert state.stated_ids("p1.1|-\n[p1.2]|Provide a bond\np1.3|\nnotes\nEND|2", ["p1.1", "p1.2", "p1.3"]) == {"p1.1", "p1.2"}
    assert state.covered("p1.1|-\n[p1.2]|Provide a bond\np1.3|\nnotes\nEND|2", ["p1.1", "p1.2", "p1.3"]) == 2


def test_a_label_written_in_front_of_a_statement_is_dropped():
    ids = ["p1.1", "p1.2", "p1.3"]
    leaked = state.parse_statements("p1.1|X: The City may reject it\np1.2|R, post-award: Verify compliance\np1.3|RFP issued: 2024-05-10", ids, RFP).statements
    assert leaked == {"p1.1": "The City may reject it", "p1.2": "Verify compliance", "p1.3": "RFP issued: 2024-05-10"}


def test_a_deal_notes_code_written_in_front_of_a_statement_is_dropped():
    ids = ["p1.1", "p1.2", "p1.3"]
    text = "p1.1|BUDGET: £2m approved\np1.2|X: The client is local\np1.3|Budget: held"
    deal = state.parse_statements(text, ids, playbooks.load("deal-notes")).statements
    assert deal == {"p1.1": "£2m approved", "p1.2": "X: The client is local", "p1.3": "Budget: held"}
    rfp = state.parse_statements(text, ids, RFP).statements
    assert rfp == {"p1.1": "BUDGET: £2m approved", "p1.2": "The client is local", "p1.3": "Budget: held"}


def fact(main, ids, statements, texts, sections=None):
    sections = sections or {i: "" for i in texts}
    got = state.fact_text(main, ids, statements, texts=texts, sections=sections)
    return got.text, got.text_from


def test_a_fact_in_the_source_words_drops_markdown_emphasis():
    texts = {"p9.1": "**2024-05-13, SW.** RFP out 5/10 at `noon`."}
    # no statement: the fact keeps the source's words, without the emphasis marks
    assert fact("p9.1", ["p9.1"], {}, texts) == ("2024-05-13, SW. RFP out 5/10 at noon.", "rfp")
    # a statement whose date was written without its year in the source now passes
    assert fact("p9.1", ["p9.1"], {"p9.1": "The RFP was released 2024-05-10."}, texts) == ("The RFP was released 2024-05-10.", "model")


def test_a_statement_with_a_figure_the_unit_lacks_shows_the_source_words():
    texts = {"p2.1": "The system shall support 500 concurrent users."}
    assert fact("p2.1", ["p2.1"], {"p2.1": "Support 900 concurrent users"}, texts) == (texts["p2.1"], "rfp")
    assert fact("p2.1", ["p2.1"], {"p2.1": "Support 500 concurrent users"}, texts)[1] == "model"
    # a figure only the section heading has is still the document's
    assert fact("p2.1", ["p2.1"], {"p2.1": "Section 5 applies"}, {"p2.1": "It applies."}, {"p2.1": "5. Scope"})[1] == "model"


def test_a_fact_of_several_units_is_stated_from_all_of_them():
    texts = {
        "p1.1": "Full users require full access to the identified function.",
        "p1.2": "Whereas limited users will require limited access (reports, queries).",
    }
    ids = ["p1.1", "p1.2"]
    main = "Full users need full access to their function."
    # the continuation's statement adds a point the main one lacks: both are kept
    both = {"p1.1": main, "p1.2": "Limited users get limited access, such as reports and queries."}
    assert fact("p1.1", ids, both, texts) == (main + " " + both["p1.2"], "model")
    # the continuation states the whole point the two make: it replaces the main one
    whole = {"p1.1": main, "p1.2": "Full users need full access to their function; limited users get reports and queries only."}
    assert fact("p1.1", ids, whole, texts) == (whole["p1.2"], "model")
    # the continuation repeats the main one: nothing is added
    assert fact("p1.1", ids, {"p1.1": main, "p1.2": "Full users need full access."}, texts) == (main, "model")
    # no statement for the main unit: the RFP's own words, never the continuation's point alone
    assert fact("p1.1", ids, {"p1.2": both["p1.2"]}, texts)[1] == "rfp"


def test_a_statement_that_drops_a_qualifier_or_list_item_keeps_the_source_words():
    src = ("Experience in the state is preferred, it is not mandatory. The proposal must describe: "
           "A. Project governance structure B. Data migration activities C. Testing approach")
    texts = {"p1.1": src}
    full = "State experience is preferred but not mandatory; describe project governance, data migration and the testing approach."
    assert fact("p1.1", ["p1.1"], {"p1.1": full}, texts) == (full, "model")
    # the preference is gone: the RFP's words
    assert fact("p1.1", ["p1.1"], {"p1.1": "Describe project governance, data migration and testing approach."}, texts)[1] == "rfp"
    # a list item is gone: the RFP's words
    assert fact("p1.1", ["p1.1"], {"p1.1": "State experience is preferred; describe governance and testing."}, texts)[1] == "rfp"
    assert state.dropped("Bids are due Friday.", "Bids are due Friday unless the City extends it.") == ["an exception"]
    assert state.dropped("Bids are due Friday regardless.", "Bids are due Friday, regardless of weather.") == []
    assert state.dropped("Describe it.", "Describe it if any.") == ["'optional'"]


def test_list_items_follow_the_markers_in_sequence_only():
    assert state.list_items("Must include: 1. A cover letter 2. Pricing 3. References") == ["A cover letter", "Pricing", "References"]
    assert state.list_items("Insured by U.S. Bank and N.C. State agencies.") == []  # markers out of sequence
    assert state.list_items("(a) Only one item here.") == []


# --- a statement that names the units it used -------------------------------------------------


def stated(main, ids, statements, texts, named=None):
    return state.fact_text(main, ids, statements, texts=texts, sections={i: "" for i in texts}, named=named)


DISCOUNT = {"p1.1": "Approved to go to 18% off on a 3-year commit.", "p1.2": "Anything deeper needs CRO sign-off."}
DEEPER = {"p1.2": "Any discount deeper than 18% needs CRO sign-off."}


def test_an_old_style_line_names_no_unit():
    ids = ["p1.1", "p1.2", "p1.3"]
    got = state.parse_statements("p1.1|Provide a bond\np1.2|Provide a bond|\np1.3|Provide a bond| \nEND|3", ids, RFP)
    assert got.statements == {i: "Provide a bond" for i in ids} and got.named == {}


def test_a_line_names_one_unit_or_several():
    ids = ["p1.1", "p1.2", "p1.3"]
    text = "p1.1|Fee is 5%\np1.2|Fee is 5% for a year|p1.1\np1.3|Fee is 5% for a year, in London| [p1.1] , p1.2,,p1.2 \nEND|3"
    got = state.parse_statements(text, ids, RFP)
    assert got.statements == {"p1.1": "Fee is 5%", "p1.2": "Fee is 5% for a year", "p1.3": "Fee is 5% for a year, in London"}
    assert got.named == {"p1.2": ("p1.1",), "p1.3": ("p1.1", "p1.2")}
    assert state.stated_ids(text, ids) == set(ids)


def test_a_figure_only_a_named_unit_has_keeps_the_statement():
    got = stated("p1.2", ["p1.2"], DEEPER, DISCOUNT, named={"p1.2": ("p1.1",)})
    assert (got.text, got.text_from, got.uses, got.refused) == (DEEPER["p1.2"], "model", ("p1.1",), "")


def test_the_same_statement_without_naming_the_unit_is_refused():
    got = stated("p1.2", ["p1.2"], DEEPER, DISCOUNT)
    assert (got.text, got.text_from, got.uses) == (DISCOUNT["p1.2"], "rfp", ())
    assert got.refused == "figure not in its units: 18"


def test_a_figure_in_neither_its_units_nor_the_named_ones_is_refused():
    got = stated("p1.2", ["p1.2"], {"p1.2": "Any discount deeper than 25% needs CRO sign-off."}, DISCOUNT, named={"p1.2": ("p1.1",)})
    assert got.text_from == "rfp" and got.uses == () and got.refused == "figure not in its units or the units it names: 25"


def test_an_unknown_named_unit_refuses_the_statement_and_is_named():
    got = stated("p1.2", ["p1.2"], DEEPER, DISCOUNT, named={"p1.2": ("p1.1", "p9.99")})
    assert got.text_from == "rfp" and got.uses == () and "p9.99" in got.refused and "p1.1" not in got.refused


def test_a_named_unit_does_not_excuse_a_dropped_qualifier():
    texts = {"p1.1": "Fee is 5%.", "p1.2": "Fee is 5% unless waived."}
    got = stated("p1.2", ["p1.2"], {"p1.2": "Fee is 5%."}, texts, named={"p1.2": ("p1.1",)})
    assert got.text_from == "rfp" and got.refused == "drops an exception"


def test_a_fact_of_a_main_unit_and_a_continuation_takes_the_units_both_name():
    texts = {"p1.1": "Rate card is attached.", "p1.2": "Base fee is 5%.", "p1.3": "Setup fee is 7%.", "p1.4": "Both start in May."}
    statements = {"p1.3": "Base fee is 5% and the setup fee is 7%.", "p1.4": "Base fee is 5% and the setup fee is 7%, from May."}
    got = stated("p1.3", ["p1.3", "p1.4"], statements, texts, named={"p1.3": ("p1.2",), "p1.4": ("p1.3", "p1.2", "p1.1")})
    assert got.text_from == "model" and got.uses == ("p1.1", "p1.2")  # the fact's own p1.3 is not a use; document order


def test_a_statement_that_names_nothing_is_decided_as_before():
    assert state.fact_text("p1.1", ["p1.1"], {"p1.1": "Support 500 users"}, texts={"p1.1": "Support 500 users."},
                           sections={"p1.1": ""}, named={}) == state.Stated("Support 500 users", "model")


PAGES = [Page(1, "1", [Paragraph.of("Approved to go to 18% off on a 3-year commit. Anything deeper needs CRO sign-off. Bids close soon.")])]


async def test_a_fact_stores_the_units_a_kept_statement_used_and_the_report_lists_refusals():
    doc = tag_pages("deal", PAGES)
    assert list(doc.anchors) == ["p1.1", "p1.2", "p1.3"]
    labels = {"p1.1": "D", "p1.2": "R", "p1.3": "D"}
    kept = await run(doc, scripted(labels=labels, statements={"p1.2": "Any discount deeper than 18% needs CRO sign-off.|p1.1",
                                                              "p1.1": "Discount of up to 18% on a 3-year commit"}, check="END|0\n"))
    by_unit = {f["citations"][0]["id"]: f for f in kept.facts}
    f = by_unit["p1.2"]
    assert f["text_from"] == "model" and [u["id"] for u in f["uses"]] == ["p1.1"] and f["uses"][0]["doc_id"] == "deal"
    assert [c["id"] for c in f["citations"]] == ["p1.2"] and f["source_text"] == "Anything deeper needs CRO sign-off."
    assert "uses" not in by_unit["p1.1"] and "uses" not in by_unit["p1.3"]  # named nothing, or no statement
    assert kept.report["statements_refused"] == []

    refused = await run(doc, scripted(labels=labels, statements={"p1.2": "Any discount deeper than 18% needs CRO sign-off.",
                                                                 "p1.3": "Bids close on 2027-03-03|p9.99"}, check="END|0\n"))
    by_unit = {f["citations"][0]["id"]: f for f in refused.facts}
    assert by_unit["p1.2"]["text_from"] == "rfp" and "uses" not in by_unit["p1.2"]
    assert by_unit["p1.2"]["text"] == "Anything deeper needs CRO sign-off."
    assert refused.report["statements_refused"] == [
        {"id": "p1.2", "reason": "figure not in its units: 18"},
        {"id": "p1.3", "reason": "names a unit the document does not have: p9.99"},
    ]
