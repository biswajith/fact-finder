"""The [[outline:ID]] line of an answer is kept only for an outline the bid has stored. No model is called."""

from ledger_kit import make_ledger

from fact_extractor.chat.blocks import clean_blocks
from fact_extractor.outline.stored import store_outline


def test_an_outline_line_is_kept_only_for_an_outline_the_bid_stored():
    text = "Done. [[outline:o_0123456789]]\n[[outline:o_9999999999]]"
    assert clean_blocks(text, set(), outlines={"o_0123456789"}) == "Done.\n[[outline:o_0123456789]]\n"
    assert clean_blocks("[[outline:o_0123456789]]", set(), calendars={"o_0123456789"}) == ""


def test_the_turn_keeps_the_marker_of_a_stored_outline(tmp_path):
    ledger = make_ledger(tmp_path)
    stored = store_outline(ledger.bid.paths, {"about": "x", "created": "2026-12-06T10:00:00+00:00"})
    from fact_extractor.outline.stored import stored_outlines

    assert clean_blocks(f"[[outline:{stored['id']}]]", set(), outlines=stored_outlines(ledger.bid.paths)) == f"[[outline:{stored['id']}]]"
