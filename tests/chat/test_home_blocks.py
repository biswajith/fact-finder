"""The markers of an answer on the Bids page: only the ones that name a bid and a fact the workspace has. No model is called."""

from fact_extractor.chat.home.blocks import clean_home

FACTS = {"alpha": {"f_a2"}, "beta": {"f_b2"}}
BIDS = ["alpha", "beta"]


def test_a_source_names_its_bid_and_a_fact_that_bid_has():
    text = "\n".join(["[[source:alpha/f_a2]]", "[[source:alpha/f_b2]]", "[[source:beta/f_b2]]", "[[source:f_a2]]", "[[source:gamma/f_a2]]"])
    assert clean_home(text, FACTS, BIDS) == "[[source:alpha/f_a2]]\n[[source:beta/f_b2]]"


def test_a_bid_outside_the_context_is_not_cited():
    assert clean_home("[[source:beta/f_b2]]\n[[open:beta]]\n[[open:alpha]]", FACTS, ["alpha"]) == "[[open:alpha]]"


def test_open_names_one_bid_that_exists():
    assert clean_home("Open Alpha to change this.\n[[open:alpha]]\n[[open:nowhere]]\n[[open:alpha,beta]]", FACTS, BIDS) \
        == "Open Alpha to change this.\n[[open:alpha]]"


def test_every_other_kind_of_marker_is_dropped():
    text = "A\n[[timeline:f_a2,f_a2]]\n[[summary:w_1]]\n[[chart:c_1]]\n[[outline:o_1]]\n[[table:t_1]]\n[[more:Show more]]\nB"
    assert clean_home(text, FACTS, BIDS) == "A\nB"


def test_a_marker_in_a_sentence_gets_a_line_of_its_own_and_a_dropped_one_leaves_the_sentence():
    got = clean_home("Due March 3 [[source:alpha/f_a2]] for Alpha, and [[chart:c_1]] more.", FACTS, BIDS)
    assert got == "Due March 3\n[[source:alpha/f_a2]]\nfor Alpha, and  more."


def test_an_inline_cite_is_kept_on_the_same_terms():
    got = clean_home("Alpha is due March 3 [alpha/f_a2]; beta says [beta/f_zz], and [gamma/f_a2] [alpha/f_b2].", FACTS, BIDS)
    assert got == "Alpha is due March 3 [alpha/f_a2]; beta says, and."


def test_with_no_bid_in_context_the_caller_gives_the_facts_it_showed():
    assert clean_home("[[source:alpha/f_a2]]\n[[source:alpha/f_a3]]", {"alpha": {"f_a2"}}, ["alpha", "beta"]) == "[[source:alpha/f_a2]]"
