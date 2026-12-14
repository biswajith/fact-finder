"""The company rules store: ids, validation with its reasons, the approvers in use, and the file."""

import json

import pytest

from fact_extractor.company import RuleBook, RuleNotFound
from fact_extractor.domain.errors import Refused
from fact_extractor.store import Layout


@pytest.fixture
def book(tmp_path):
    return RuleBook(Layout(tmp_path))


def add(book, name="Price validity", words="Prices are valid for 90 days.", approver="VP of Sales", no_exceptions=False, on=True):
    return book.add(name=name, words=words, approver=approver, no_exceptions=no_exceptions, on=on)


def test_no_file_is_an_empty_list(book):
    v = book.view()
    assert (v.rules, v.approvers, v.changed_at) == ([], [], "")


def test_ids_are_r_numbers_and_never_reused_after_a_delete(book):
    assert [add(book).id, add(book).id] == ["r1", "r2"]
    book.delete("r2")
    assert add(book).id == "r3"


def test_the_file_has_the_rules_changed_at_and_next(book, tmp_path):
    add(book, name="  Travel  ", words=" At cost. ")
    stored = json.loads((tmp_path / "_company" / "rules.json").read_text())
    assert stored["next"] == 2 and stored["changed_at"]
    assert stored["rules"][0] | {"edited_at": ""} == {"id": "r1", "name": "Travel", "words": "At cost.", "approver": "VP of Sales",
                                                      "no_exceptions": False, "on": True, "edited_at": ""}


@pytest.mark.parametrize("fields, message", [
    ({"name": "  "}, "name must not be empty"),
    ({"words": "\n"}, "words must not be empty"),
    ({"approver": "CFO", "no_exceptions": True}, "either an approver or no_exceptions, not both"),
    ({"approver": "  ", "no_exceptions": False}, "needs an approver, or no_exceptions"),
])
def test_a_bad_rule_is_refused_with_the_reason(book, fields, message):
    with pytest.raises(Refused, match=message):
        add(book, **fields)
    assert book.view().rules == []


def test_no_exceptions_stands_in_for_an_approver(book):
    r = add(book, approver="", no_exceptions=True)
    assert (r.approver, r.no_exceptions) == ("", True)
    assert book.view().approvers == []


def test_an_approver_joins_the_existing_spelling_ignoring_case_and_spaces(book):
    add(book, approver="VP of Sales")
    assert add(book, approver="  vp  of sales ").approver == "VP of Sales"
    assert add(book, approver="VPofSales").approver == "VP of Sales"
    assert add(book, approver="VP Sales").approver == "VP Sales"


def test_a_rule_may_respell_its_own_approver(book):
    r = add(book, approver="VP of Sales")
    assert book.change(r.id, name=r.name, words=r.words, approver="vp of sales", no_exceptions=False, on=True).approver == "vp of sales"


def test_approvers_are_the_roles_in_use_even_by_rules_that_are_off_most_rules_first_then_by_name(book):
    add(book, approver="CFO")
    add(book, approver="Board", on=False)
    add(book, approver="VP of Sales")
    add(book, approver="VP of Sales")
    add(book, approver="", no_exceptions=True)
    assert [(a.role, a.rules) for a in book.view().approvers] == [("VP of Sales", 2), ("Board", 1), ("CFO", 1)]


def test_change_replaces_the_fields_and_keeps_the_id_and_order(book):
    add(book)
    add(book, name="Second")
    got = book.change("r1", name="Validity", words="Sixty days.", approver="", no_exceptions=True, on=False)
    assert (got.id, got.name, got.on, got.no_exceptions) == ("r1", "Validity", False, True)
    assert [r.id for r in book.view().rules] == ["r1", "r2"]


def test_a_refused_change_leaves_the_rule_as_it_was(book):
    add(book)
    with pytest.raises(Refused):
        book.change("r1", name="", words="x", approver="CFO", no_exceptions=False, on=True)
    assert book.view().rules[0].name == "Price validity"


def test_an_unknown_id_names_the_id(book):
    with pytest.raises(RuleNotFound, match="r9"):
        book.delete("r9")
    with pytest.raises(RuleNotFound, match="r9"):
        book.change("r9", name="a", words="b", approver="c", no_exceptions=False, on=True)
