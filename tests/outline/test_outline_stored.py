"""Storing a built outline under an ID worked out from it. No model is called."""

import pytest
from chatkit import make_ledger

from fact_extractor.outline.stored import ID, latest_outline, outline_id, store_outline, stored_outline, stored_outlines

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
