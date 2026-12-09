"""The outline page's `repair`: what the check of the draft found and did, in words, from the stored record; empty without one."""

import pytest
from api.test_api_outline_page import OLD, RECORD, page, store, units  # noqa: F401  (the fixture of the page tests: the bid's units)


REPAIR = {
    "after": {"parts": []}, "turns": 2, "refusals": [], "questions": [], "review_dropped": [],
    "findings": [
        {"id": "M1-aa", "check": "M1", "parts": ["S2", "S3"], "labels": [], "evidence": "", "what": "S2 and S3 repeat each other",
         "state": "fixed"},
        {"id": "K1-bb", "check": "K1", "parts": ["S9"], "labels": [], "evidence": "", "what": "S9 has no heading in the buyer's documents",
         "state": "not settled"}],
    "changes": [{"turn": 1, "tool": "merge_parts", "finding": "M1-aa", "reason": "same content", "did": "Merged S2 into S3"}],
    "parts_before": 4, "parts_after": 3, "moved_items": 5, "before_titles": [["S2", "Management"], ["S9", "Old part"]],  # a part still in the outline keeps its title of now
    "after_titles": [],
}


async def test_the_repair_is_in_words_with_the_keys_it_names(units):  # noqa: F811
    store(units, {**RECORD, "repair": REPAIR})
    status, body = await page(units)
    assert status == 200
    assert body["repair"] == {
        "findings": [
            {"id": "M1-aa", "text": "Form B Pricing schedule and Case studies repeat each other", "state": "fixed", "did": ["Merged Form B Pricing schedule into Case studies"],
             "parts": ["S2", "S3"]},
            {"id": "K1-bb", "text": "Old part has no heading in the buyer's documents", "state": "not_settled", "did": [], "parts": ["S9"]}],
        "moved_items": 5, "parts_before": 4, "parts_after": 3}


@pytest.mark.parametrize("record", [{**RECORD, "repair": {"after": {"parts": []}, "findings": [], "changes": []}}, {**RECORD, "repair": None}, OLD])
async def test_an_outline_stored_without_a_record_has_an_empty_repair(units, record):  # noqa: F811
    store(units, record)
    _, body = await page(units)
    assert body["repair"] == {"findings": [], "moved_items": 0, "parts_before": 0, "parts_after": 0}
