"""The planning fields of an outline (owner, reviewer, pages, draft due, status; an owner for the whole response and for packaging and
sending): strict checks, all-or-nothing setting on many sections, kept when the outline is made again, answered or changed in words
(matched by the part's title), and shown in the page and the download. No model is asked to set or read them; the scripted model of
the outline tests stands in for the runs that make the record."""

from __future__ import annotations

import pytest
from ledger_kit import make_ledger
from runkit import carrying_out, made_again, plain_bot, plain_outline, rich_bot, rich_outline

from fact_extractor.domain.records import text
from fact_extractor.outline import (Answer, OutlineError, Watch, answer_question, edit_outline, make_outline, page_record,
                                    planning_section, withdraw_instruction)
from fact_extractor.outline.fields import (NAME_MAX, STATUSES, check_field, fields_of, owners_of, planning_counts, planning_of, same_person,
                                           set_planning)
from fact_extractor.outline.stored import replace_outline, store_outline, stored_outline

PARTS = [{"key": f"S{n}", "title": t} for n, t in enumerate(["Technical", "Management", "Price form"], start=1)]
RECORD = {"id": "o_0123456789", "parts": PARTS}


def refused(call, *args, **kw) -> str:
    with pytest.raises(OutlineError) as e:
        call(*args, **kw)
    return str(e.value)


# ---- strict checks, one field at a time
def test_every_field_is_checked_and_an_empty_value_clears_it():
    assert check_field("owner", "  Morgan Reid ") == "Morgan Reid" and check_field("owner", "") == "" and check_field("reviewer", None) == ""
    assert check_field("budget", 6) == "6" and check_field("budget", "06") == "6" and check_field("budget", "0") == "0" and check_field("budget", "") == ""
    assert check_field("due", "2026-05-30") == "2026-05-30" and check_field("due", "") == ""
    assert check_field("status", "Writing") == "Writing" and check_field("status", "") == "Not started"


@pytest.mark.parametrize("field, value, message", [
    ("owner", "x" * (NAME_MAX + 1), f"owner: the name is {NAME_MAX + 1} characters; send a name of at most {NAME_MAX}"),
    ("reviewer", "Jordan\nLee", "reviewer: send the name on one line, with no line break or tab"),
    ("owner", True, "owner: True is not text or a whole number"),
    ("budget", "six", "budget: 'six' is not a number of pages; send a whole number from 0 to 9999, or empty to clear it"),
    ("budget", "-2", "budget: '-2' is not a number of pages; send a whole number from 0 to 9999, or empty to clear it"),
    ("budget", "2.5", "budget: '2.5' is not a number of pages; send a whole number from 0 to 9999, or empty to clear it"),
    ("budget", 10000, "budget: '10000' is not a number of pages; send a whole number from 0 to 9999, or empty to clear it"),
    ("due", "30 May", "due: '30 May' is not a date; send YYYY-MM-DD (for example 2026-05-30), or empty to clear it"),
    ("due", "2026-02-30", "due: '2026-02-30' is not a date; send YYYY-MM-DD (for example 2026-05-30), or empty to clear it"),
    ("due", "20260530", "due: '20260530' is not a date; send YYYY-MM-DD (for example 2026-05-30), or empty to clear it"),
    ("status", "done", f"status: 'done' is not a status; send one of {', '.join(STATUSES)}"),
    ("colour", "red", "'colour' is not a planning field; the fields are owner, reviewer, budget, due, status"),
])
def test_a_wrong_value_is_refused_naming_the_field_and_what_to_send(field, value, message):
    assert refused(check_field, field, value) == message


# ---- setting on many sections, all or nothing
def test_fields_are_set_on_many_sections_and_the_old_values_are_told_for_an_undo():
    new, changes = set_planning(RECORD, ["S1", "S3"], {"owner": "Morgan Reid", "budget": 6, "status": "Writing"})
    assert [(p["key"], fields_of(p)) for p in new["parts"]] == [
        ("S1", {"owner": "Morgan Reid", "reviewer": "", "budget": "6", "due": "", "status": "Writing"}),
        ("S2", {"owner": "", "reviewer": "", "budget": "", "due": "", "status": "Not started"}),
        ("S3", {"owner": "Morgan Reid", "reviewer": "", "budget": "6", "due": "", "status": "Writing"})]
    assert changes[0] == {"key": "S1", "title": "Technical", "was": {"owner": "", "budget": "", "status": "Not started"},
                          "now": {"owner": "Morgan Reid", "budget": "6", "status": "Writing"}}
    assert "owner" not in RECORD["parts"][0]  # the record given is not changed
    back, again = set_planning(new, ["S1", "S3"], {f: v for f, v in changes[0]["was"].items()})
    assert planning_of(back) == {"parts": {}, "owners": {}} and len(again) == 2  # setting the earlier values back undoes it


def test_a_value_that_is_already_there_is_no_change():
    new, _ = set_planning(RECORD, ["S1"], {"owner": "Morgan Reid"})
    same, changes = set_planning(new, ["S1", "S2"], {"owner": "Morgan Reid"})
    assert [c["key"] for c in changes] == ["S2"] and fields_of(same["parts"][1])["owner"] == "Morgan Reid"


def test_the_whole_response_and_sending_take_an_owner_only():
    new, changes = set_planning(RECORD, ["whole", "sending"], {"owner": "Ali Khan"})
    assert owners_of(new) == {"whole": "Ali Khan", "sending": "Ali Khan"} and [c["key"] for c in changes] == ["whole", "sending"]
    assert refused(set_planning, RECORD, ["S1", "whole"], {"owner": "A", "due": "2026-05-30"}) == (
        "whole: only the owner is set there; due can be set on a section")


@pytest.mark.parametrize("keys, values, message", [
    ([], {"owner": "A"}, "parts: give at least one section key"),
    (["S1"], {}, "set: give at least one field to set (owner, reviewer, budget, due, status)"),
    (["S1", "S9"], {"owner": "A"}, "'S9' is not a section of outline o_0123456789; the keys are S1, S2, S3 and whole (the whole response) and "
                                  "sending (packaging and sending)"),
    (["S1", "S1"], {"owner": "A"}, "a section is listed twice: S1"),
    (["S1", "S2"], {"owner": "A", "due": "soon"}, "due: 'soon' is not a date; send YYYY-MM-DD (for example 2026-05-30), or empty to clear it"),
    (["S1"], {"owner": "A", "mood": "ok"}, "'mood' is not a planning field; the fields are owner, reviewer, budget, due, status"),
])
def test_a_wrong_call_changes_nothing_and_says_which_part_is_wrong(keys, values, message):
    assert refused(set_planning, RECORD, keys, values) == message


def test_the_same_person_as_owner_and_reviewer_is_found_and_the_counts_say_who_is_missing():
    new, _ = set_planning(RECORD, ["S1"], {"owner": "Jordan  Lee", "reviewer": "jordan lee"})
    new, _ = set_planning(new, ["S2"], {"owner": "Morgan Reid", "budget": 4, "due": "2026-05-30"})
    assert same_person(new["parts"][0]) and not same_person(new["parts"][1]) and not same_person(new["parts"][2])
    assert planning_counts(new) == {"no_owner": 1, "no_reviewer": 2, "with_budget": 1, "with_due": 1}


# ---- the download and the page
def test_the_download_shows_each_section_s_fields_when_any_is_set_and_nothing_otherwise():
    assert planning_section(RECORD) == ""
    new, _ = set_planning(RECORD, ["S1", "S2"], {"owner": "Morgan | Reid", "budget": 6, "due": "2026-05-30", "status": "In review"})
    new, _ = set_planning(new, ["sending"], {"owner": "Ali Khan"})
    assert planning_section(new).split("\n") == [
        "", "## Planning", "", "| Section | Owner | Reviewer | Pages | Draft due | Status |", "| --- | --- | --- | --- | --- | --- |",
        "| S1 Technical | Morgan / Reid | - | 6 | 2026-05-30 | In review |", "| S2 Management | Morgan / Reid | - | 6 | 2026-05-30 | In review |",
        "| S3 Price form | - | - | - | - | Not started |", "", "Owner of the whole response: not set",
        "Owner of packaging and sending: Ali Khan", ""]


async def test_the_page_shows_the_fields_read_back_after_they_are_stored_in_place(tmp_path):
    ledger, _, made = await plain_outline(tmp_path)
    paths = ledger.bid.paths
    stored = store_outline(paths, {k: v for k, v in made.items() if k != "id"})
    new, _ = set_planning(stored, ["S1"], {"owner": "Morgan Reid", "reviewer": "Morgan Reid", "budget": 6})
    new, _ = set_planning(new, ["whole"], {"owner": "Morgan Reid"})
    replace_outline(paths, new)
    again = stored_outline(paths, stored["id"])
    assert again is not None and again["id"] == stored["id"] and again["created"] == stored["created"]
    page = page_record(again, closed={}, links=[])
    s1 = page["parts"][0]
    assert (s1["owner"], s1["reviewer"], s1["budget"], s1["status"], s1["owner_is_reviewer"]) == ("Morgan Reid", "Morgan Reid", "6", "Not started", True)
    assert page["parts"][1]["owner"] == "" and page["owners"] == {"whole": "Morgan Reid", "sending": ""}
    assert page["planning"] == {"no_owner": 2, "no_reviewer": 2, "with_budget": 1, "with_due": 0}


def test_an_outline_not_stored_returns_nothing_to_replace(tmp_path):
    with pytest.raises(ValueError):
        replace_outline(make_ledger(tmp_path).bid.paths, {"id": "o_0123456789", "parts": []})


# ---- kept when the outline is made again, answered or changed in words (by title)
FIELDS = {"owner": "Morgan Reid", "reviewer": "Jordan Lee", "budget": 6, "due": "2026-05-30", "status": "Writing"}


async def with_fields(tmp_path):
    ledger, view, made = await plain_outline(tmp_path)
    record, _ = set_planning(made, ["S1"], FIELDS)
    record, _ = set_planning(record, ["sending"], {"owner": "Ali Khan"})
    return ledger, view, record


async def test_the_fields_are_kept_when_the_outline_is_made_again_by_the_parts_title_not_its_key(tmp_path):
    ledger, view, record = await with_fields(tmp_path)
    assert planning_of(record) == {"parts": {"3 Technical": {"owner": "Morgan Reid", "reviewer": "Jordan Lee", "budget": "6", "due": "2026-05-30",
                                                             "status": "Writing"}}, "owners": {"sending": "Ali Khan"}}
    new = await make_outline(made_again(), ledger, view, about="the whole response", planning=planning_of(record))
    assert [(p["key"], p["title"]) for p in new["parts"]][1] == ("S2", "3 Technical")  # the part has another key now
    assert [(p["key"], fields_of(p)) for p in new["parts"] if text(p, "owner")] == [("S2", {"owner": "Morgan Reid", "reviewer": "Jordan Lee", "budget": "6",
                                                                                         "due": "2026-05-30", "status": "Writing"})]
    assert new["owners"] == {"whole": "", "sending": "Ali Khan"}
    assert all(fields_of(p)["status"] == "Not started" for p in new["parts"] if p["title"] != "3 Technical")


async def test_a_part_whose_title_changed_loses_its_fields_by_design(tmp_path):
    ledger, view, record = await with_fields(tmp_path)
    renamed = {**record, "parts": [{**p, "title": "Technical approach"} if p["key"] == "S1" else p for p in record["parts"]]}
    new = await make_outline(plain_bot(), ledger, view, about="the whole response", planning=planning_of(renamed))
    assert not any(text(p, "owner") or text(p, "budget") for p in new["parts"]) and new["owners"] == {"whole": "", "sending": "Ali Khan"}


async def test_an_outline_made_with_no_earlier_one_has_no_fields_set(tmp_path):
    _, _, made = await plain_outline(tmp_path)
    assert planning_of(made) == {"parts": {}, "owners": {}} and all(fields_of(p)["status"] == "Not started" for p in made["parts"])


async def test_the_fields_are_kept_by_a_change_in_words_and_by_withdrawing_it(tmp_path):
    ledger, view, record = await with_fields(tmp_path)
    move = [[{"tool": "move_items", "labels": ["R3"], "from": "S1", "to": "S3"}, {"tool": "done"}]]
    got = await edit_outline(plain_bot(repair=carrying_out(move)), ledger, view, record=record, words="answer R3 in the price form", watch=Watch())
    assert got.record is not None and planning_of(got.record) == planning_of(record)
    store = {"id": "o_aaaaaaaaaa", **got.record}
    out = await withdraw_instruction(plain_bot(), ledger, view, record=store, instruction="I1", watch=Watch())
    assert out.record is not None and planning_of(out.record) == planning_of(record)


async def test_the_fields_are_kept_by_an_answer_that_changes_the_outline(tmp_path):
    ledger, view, record = await rich_outline(rich_bot(), tmp_path)
    record, _ = set_planning(record, ["S3"], {"owner": "Morgan Reid", "status": "Done"})
    ask = text(record["questions"][0], "finding")
    got = await answer_question(plain_bot(), ledger, view, record=record, answer=Answer(ask, "1"))
    assert got.record is not None and [p["key"] for p in got.record["parts"]] == ["S1", "S3"]  # S2 was merged into S3
    assert [(p["key"], p["owner"], p["status"]) for p in got.record["parts"]] == [("S1", "", "Not started"), ("S3", "Morgan Reid", "Done")]
