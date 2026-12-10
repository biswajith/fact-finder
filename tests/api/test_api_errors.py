"""How a refusal reaches the client: a mistake in what was sent keeps its words; a damaged stored file or a server fault is a 500."""

from __future__ import annotations

import logging

from fact_extractor.api.errors import SERVER_FAULT
from fact_extractor.bid.manifest import Bid
from fact_extractor.store import Layout


async def test_a_damaged_manifest_is_a_500_that_names_the_file(root, c):
    Bid(Layout(root), "b1").paths.manifest.write_text("{", encoding="utf-8")
    r = await c.get("/api/bids/b1")
    assert r.status_code == 500
    assert "bid.json" in r.json()["detail"]
    assert "Expecting" not in r.text


async def test_an_unexpected_value_error_is_a_500_with_a_fixed_sentence(c, monkeypatch, caplog):
    def boom(_bid):
        raise ValueError("internal detail")

    monkeypatch.setattr("fact_extractor.api.bids.bid_view", boom)
    with caplog.at_level(logging.ERROR):
        r = await c.get("/api/bids/b1")
    assert r.status_code == 500
    assert r.json() == {"detail": SERVER_FAULT}
    assert "internal detail" in caplog.text


async def test_a_mistake_in_what_was_sent_keeps_its_words(c):
    r = await c.patch("/api/bids/b1", json={"due": "tomorrow"})
    assert r.status_code == 400
    assert r.json() == {"detail": "the due date must be YYYY-MM-DD"}
