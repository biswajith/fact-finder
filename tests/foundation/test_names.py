"""domain/names.py: the names a bid's facts mention, joined by code."""

from fact_extractor.domain import names as N
from fact_extractor.domain.records import Rec


def fact(i: str, names: list[str], key: str = "", value: str = "") -> Rec:
    return {"fact_id": i, "mentions": [*names], "key": key, "value": value}


FACTS = [
    fact("f1", ["Jane Roe", "Water Department"]),
    fact("f2", ["Jane"]),
    fact("f3", ["Roe"], "billing.users", "40 users"),
    fact("f4", ["water department"]),
    fact("f5", [], "billing.users", "60 users"),
    fact("f6", ["Acme Partners", "Acme Labs"]),
    fact("f7", ["Acme"]),
]


def test_a_name_is_compared_without_case_possessive_or_leading_article():
    assert N.mention_key("The City's Water Office") == "city water office"


def test_spellings_of_one_name_are_joined():
    by = {n.name: n for n in N.names(FACTS)}
    assert by["Jane Roe"].fact_ids == ["f1", "f2", "f3"]  # a first name and a surname of one longer name
    assert by["Water Department"].fact_ids == ["f1", "f4"]  # case only
    assert by["Acme"].fact_ids == ["f7"]  # one word of two longer names stays its own


def test_about_gives_the_named_facts_and_the_same_values():
    found, named, near = N.about(FACTS, "roe")
    assert [n.name for n in found] == ["Jane Roe"]
    assert [f["fact_id"] for f in named] == ["f1", "f2", "f3"]
    assert [f["fact_id"] for f in near] == ["f5"]  # states the key f3 states
    assert N.about(FACTS, "nobody")[0] == []
    assert [n.name for n in N.find(N.names(FACTS), "Acme")][0] == "Acme"


def test_brackets_and_lowercase_words_do_not_join_wrongly():
    fs = [fact("a", ["Acme Research Group (Acme)"]), fact("b", ["Acme Research Group"]), fact("e", ["Acme"]),
          fact("c", ["payroll"]), fact("d", ["Payroll Cloud Service"])]
    by = {n.name: n for n in N.names(fs)}
    assert by["Acme Research Group (Acme)"].fact_ids == ["a", "b", "e"]
    assert by["payroll"].fact_ids == ["c"]  # a lowercase word is a topic, not a short name
