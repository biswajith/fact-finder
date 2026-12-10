"""The time a due date was typed is kept (bid/details.py), so a document uploaded later can be told from one uploaded before."""

import re

from fact_extractor.bid import details
from fact_extractor.bid.manifest import create_bid
from fact_extractor.store import Layout

STAMP = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z"


def test_a_typed_due_date_is_stamped_when_it_changes_and_not_when_it_is_sent_again(tmp_path):
    bid = create_bid(Layout(tmp_path), "Stamp")
    assert bid.manifest().due_set_at == ""
    details.update(bid, {"due": "2027-04-01"})
    first = bid.manifest().due_set_at
    assert re.fullmatch(STAMP, first)
    m = bid.manifest()
    m.due_set_at = "2026-12-01T10:00:00Z"
    bid.save(m)
    details.update(bid, {"due": "2027-04-01", "name": "Stamp 2"})  # the same date again: still as typed
    assert bid.manifest().due_set_at == "2026-12-01T10:00:00Z"
    details.update(bid, {"due": "2027-05-01"})
    assert bid.manifest().due_set_at != "2026-12-01T10:00:00Z"
    details.update(bid, {"due": None})
    assert (bid.manifest().due, bid.manifest().due_set_at) == (None, "")


def test_a_bid_made_with_a_due_date_stamps_it(tmp_path):
    assert re.fullmatch(STAMP, create_bid(Layout(tmp_path), "Made", due="2027-04-01").manifest().due_set_at)


def test_stamp_due_keeps_the_time_given(tmp_path):
    bid = create_bid(Layout(tmp_path), "Stamp", due="2027-04-01")
    details.stamp_due(bid, "2026-12-02T09:00:00Z")
    assert (bid.manifest().due, bid.manifest().due_set_at) == ("2027-04-01", "2026-12-02T09:00:00Z")
