"""What a built-in card holds, decided from its stored rows: stated, unverified, not stated, and when a card is usable."""

from overviewkit import CITING, EMPTY, section

from fact_extractor.summaries import status


def test_a_row_is_stated_unverified_or_not_stated():
    assert status.row_state({"fact_ids": ["f_1"], "checked": True}) == "stated"
    assert status.row_state({"fact_ids": ["f_1"], "checked": False}) == "unverified"
    assert status.row_state({"fact_ids": [], "checked": False}) == "not stated"
    assert status.row_state({"fact_ids": []}) == "not stated"


def test_a_card_that_cites_a_fact_is_usable_even_when_it_is_not_verified():
    s = status.status_of(section("scoring", rows=[{"row": "A", "fact_ids": ["f_1"], "checked": False}, *EMPTY]))
    assert s.rows == ("unverified", "not stated") and s.usable and s.cited == 1 and s.stated == 0
    assert status.status_of(section("scoring", rows=CITING)).rows == ("stated", "not stated")


def test_a_written_card_with_no_fact_cited_is_not_usable():
    s = status.status_of(section("scoring", rows=EMPTY))
    assert s.written and not s.usable


def test_a_written_card_with_no_fact_read_is_not_usable_even_if_a_row_cites():
    assert not status.status_of(section("scoring", rows=CITING, facts=0)).usable


def test_a_card_not_written_or_failed_is_kept():
    never = status.status_of(section("scoring", written=False))
    assert not never.written and never.usable
    failed = status.status_of(section("scoring", rows=EMPTY, error="ModelUnavailable: down"))
    assert not failed.written and failed.usable
