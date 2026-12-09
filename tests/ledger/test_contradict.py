"""Own words that contradict the pick (ledger/contradict.py): pure."""

import pytest

from fact_extractor.ledger.contradict import contradicts_pick


def option(label: str, value: str = "", citation: str = "") -> dict:  # type: ignore[type-arg]
    changes = [{"op": "set_value", "key": "k", "value": value, "kind": "decision"}] if value else []
    return {"label": label, "text": "", "changes": changes, "citation": {"id": citation} if citation else None}


KEY = {"options": [option("The value is 40", "40"), option("The value is 60", "60"), {"label": "Ask the buyer", "changes": [], "question": True}]}


@pytest.mark.parametrize("words", [
    "Actually 60 full users is right, use that number.",
    "it is 60.", "We need sixty? No: 60,", "60.0 users", "Use $60 per user",
])
def test_fires_when_the_words_state_the_value_of_another_option(words):
    assert contradicts_pick(KEY, [0], words)


@pytest.mark.parametrize("words", [
    "Actually 40 is right, though some say 60.",  # also the picked value: a comparison
    "Use 40 everywhere.",
    "Check this with the buyer before the call.",  # no value
    "It is 400 users.", "Version 6.0 of the module", "about 600",  # other numbers
    "",
    "   ",
])
def test_does_not_fire_without_another_options_value_or_when_the_picked_one_is_there(words):
    assert not contradicts_pick(KEY, [0], words)


def test_does_not_fire_without_picks_or_with_nothing_to_compare():
    assert not contradicts_pick(KEY, [], "60 is right")
    assert not contradicts_pick(KEY, [9], "60 is right")
    assert not contradicts_pick(KEY, [2], "60 is right")  # "Ask the buyer"
    keep = {"options": [option("Keep both"), option("Use 60", "60")]}
    assert not contradicts_pick(keep, [0], "60 is right")  # the picked option holds no value
    novalues = {"options": [option("A"), option("B")]}
    assert not contradicts_pick(novalues, [0], "B is right")
    assert not contradicts_pick({"options": [option("A", "40"), option("B")]}, [0], "60 is right")  # the other holds none


def test_numbers_are_compared_as_numbers_in_their_usual_forms():
    c = {"options": [option("a", "1000"), option("b", "£1,500")]}
    assert contradicts_pick(c, [0], "It is 1500 in total") and contradicts_pick(c, [0], "It is 1,500.00")
    assert not contradicts_pick(c, [1], "It is 1500 in total")
    units = {"options": [option("a", "40 full users"), option("b", "60 full users")]}
    assert contradicts_pick(units, [0], "60") and not contradicts_pick(units, [0], "40 and 60")


def test_dates_are_compared_as_dates_in_their_usual_forms():
    c = {"options": [option("a", "3 March 2027"), option("b", "2027-03-10")]}
    for words in ("Use 10 March 2027", "Use March 10, 2027", "use the 10th of March 2027", "10/3/2027", "10 Mar"):
        assert contradicts_pick(c, [0], words), words
    assert not contradicts_pick(c, [0], "Use 3 March 2027 and 10 March")
    assert not contradicts_pick(c, [0], "Use 11 March 2027")
    assert not contradicts_pick(c, [0], "Use 10 March 2026")  # a different year
    assert not contradicts_pick(c, [0], "a gap of 10 days")  # a date's day is not a bare number of the date


def test_text_values_match_as_whole_words_and_a_citation_by_its_id():
    c = {"options": [option("a", "Net 30"), option("b", "Net 60 days")]}
    assert contradicts_pick(c, [0], "no, it is NET  60 days") and not contradicts_pick(c, [0], "Net 600 days")
    cite = {"kind": "source", "options": [option("first", citation="p1.1"), option("second", citation="p3.2")]}
    assert contradicts_pick(cite, [0], "The one on p3.2 is right") and not contradicts_pick(cite, [0], "p1.1 and p3.2 differ")
    assert not contradicts_pick(cite, [0], "the second one")  # a side named in other words: the model decides
