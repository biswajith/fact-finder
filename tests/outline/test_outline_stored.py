"""Storing a built outline under an ID worked out from it. No model is called."""

import pytest
from ledger_kit import make_ledger

from fact_extractor.outline.stored import (ID, close_question, closed_path, closed_questions, latest_outline, outline_id, store_outline,
                                           stored_outline, stored_outlines)

RECORD = {"about": "Bid A", "created": "2026-12-06T10:00:00+00:00", "parts": [], "markdown": "# Outline"}


def test_the_id_comes_from_the_record_and_is_the_same_every_time():
    assert ID.fullmatch(outline_id(RECORD)) and outline_id(RECORD) == outline_id(dict(reversed(RECORD.items())))
    assert outline_id(RECORD) != outline_id({**RECORD, "about": "Bid B"})


def test_a_stored_outline_is_read_back_with_its_id(tmp_path):
    paths = make_ledger(tmp_path).bid.paths
    assert stored_outlines(paths) == set() and latest_outline(paths) is None
    out = store_outline(paths, RECORD)
    assert out == {"id": outline_id(RECORD), **RECORD} and list(out)[0] == "id"
    assert stored_outline(paths, out["id"]) == out and stored_outlines(paths) == {out["id"]}


def test_a_record_that_has_an_id_is_refused(tmp_path):
    with pytest.raises(ValueError):
        store_outline(make_ledger(tmp_path).bid.paths, {"id": "o_0123456789", **RECORD})


def test_an_id_that_is_not_one_is_never_read(tmp_path):
    paths = make_ledger(tmp_path).bid.paths
    assert stored_outline(paths, "../../manifest") is None and stored_outline(paths, "o_9999999999") is None


def test_the_latest_outline_is_the_one_created_last(tmp_path):
    paths = make_ledger(tmp_path).bid.paths
    store_outline(paths, {**RECORD, "about": "newer", "created": "2026-12-06T12:00:00+00:00"})
    store_outline(paths, {**RECORD, "about": "older", "created": "2026-12-05T12:00:00+00:00"})
    store_outline(paths, {**RECORD, "about": "middle", "created": "2026-12-06T11:00:00+00:00"})
    latest = latest_outline(paths)
    assert latest is not None and latest["about"] == "newer" and len(stored_outlines(paths)) == 3


def test_in_the_same_second_the_outline_an_answer_made_is_later_than_the_one_it_was_made_from(tmp_path):
    paths = make_ledger(tmp_path).bid.paths
    second = "2026-12-06T12:00:00+00:00"
    first = store_outline(paths, {**RECORD, "about": "first", "created": second, "answered_from": ""})
    middle = store_outline(paths, {**RECORD, "about": "middle", "created": second, "answered_from": first["id"]})
    last = store_outline(paths, {**RECORD, "about": "last", "created": second, "answered_from": middle["id"]})
    assert max([first["id"], middle["id"], last["id"]]) != last["id"]  # the IDs alone would pick the wrong one
    latest = latest_outline(paths)
    assert latest is not None and latest["about"] == "last"


def test_a_question_closed_with_no_change_is_kept_beside_the_outline_with_the_ones_closed_before(tmp_path):
    paths = make_ledger(tmp_path).bid.paths
    out = store_outline(paths, RECORD)
    assert closed_questions(paths, out["id"]) == {}
    close_question(paths, out["id"], {"finding": "M1-aaaaaa", "option": "2", "answer": "Keep it as it is", "changed": False})
    close_question(paths, out["id"], {"finding": "K3-bbbbbb", "option": "", "answer": "leave it", "changed": False})
    got = closed_questions(paths, out["id"])
    assert closed_path(paths, out["id"]).name == f"{out['id']}.closed.json" and list(got) == ["M1-aaaaaa", "K3-bbbbbb"]
    assert {k: v for k, v in got["M1-aaaaaa"].items() if k != "at"} == {"option": "2", "answer": "Keep it as it is"} and len(got["M1-aaaaaa"]["at"]) == 25
    assert stored_outlines(paths) == {out["id"]} and stored_outline(paths, out["id"]) == out  # the file beside it is not an outline


def test_a_question_of_an_outline_that_is_not_stored_cannot_be_closed(tmp_path):
    paths = make_ledger(tmp_path).bid.paths
    with pytest.raises(ValueError, match="no outline o_9999999999 for this bid"):
        close_question(paths, "o_9999999999", {"finding": "M1-aaaaaa", "option": "2", "answer": "x"})
    assert closed_questions(paths, "../../manifest") == {}
