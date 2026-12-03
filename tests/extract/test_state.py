"""STATE (extract/state.py): the statement of a unit, and the rules that decide whether a fact shows it."""

from kit import RFP

from fact_extractor import playbooks
from fact_extractor.extract import state


def test_state_task_names_the_document_the_way_the_playbook_does():
    task = state.state_task(["p1.1", "p1.2"], RFP)
    assert task.startswith("TASK STATE\nWrite exactly one line for each of these 2 units") and "the RFP" in task
    other = state.state_task(["p1.1"], playbooks.load("call-transcript"))
    assert "the RFP" not in other and "the document" in other


def test_parse_statements_drops_no_point_lines_and_what_is_not_a_statement():
    ids = ["p1.1", "p1.2", "p1.3", "p1.4"]
    assert state.parse_statements("p1.1|Provide a bond|\np1.2|-\np1.3|\nnoise\nEND|3", ids, RFP) == {"p1.1": "Provide a bond"}
    assert state.stated_ids("p1.1|-\n[p1.2]|Provide a bond\np1.3|\nnotes\nEND|2", ["p1.1", "p1.2", "p1.3"]) == {"p1.1", "p1.2"}
    assert state.covered("p1.1|-\n[p1.2]|Provide a bond\np1.3|\nnotes\nEND|2", ["p1.1", "p1.2", "p1.3"]) == 2


def test_a_label_written_in_front_of_a_statement_is_dropped():
    ids = ["p1.1", "p1.2", "p1.3"]
    leaked = state.parse_statements("p1.1|X: The City may reject it\np1.2|R, post-award: Verify compliance\np1.3|RFP issued: 2024-05-10", ids, RFP)
    assert leaked == {"p1.1": "The City may reject it", "p1.2": "Verify compliance", "p1.3": "RFP issued: 2024-05-10"}


def test_a_deal_notes_code_written_in_front_of_a_statement_is_dropped():
    ids = ["p1.1", "p1.2", "p1.3"]
    text = "p1.1|BUDGET: £2m approved\np1.2|X: The client is local\np1.3|Budget: held"
    deal = state.parse_statements(text, ids, playbooks.load("deal-notes"))
    assert deal == {"p1.1": "£2m approved", "p1.2": "X: The client is local", "p1.3": "Budget: held"}
    rfp = state.parse_statements(text, ids, RFP)
    assert rfp == {"p1.1": "BUDGET: £2m approved", "p1.2": "The client is local", "p1.3": "Budget: held"}


def fact(main, ids, statements, texts, sections=None):
    sections = sections or {i: "" for i in texts}
    return state.fact_text(main, ids, statements, texts=texts, sections=sections)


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
