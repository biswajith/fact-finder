"""The Overview layout of a bid: the default, a saved layout read back, cards added or dropped since, and the checks."""

import pytest

from fact_extractor.ledger import BadRequest
from fact_extractor.store.fs import write_json
from fact_extractor.store.layout import BidPaths
from fact_extractor.summaries import SECTIONS
from fact_extractor.summaries import layout as L


@pytest.fixture
def paths(tmp_path):
    return BidPaths(tmp_path)


def keys(view):
    return [c["key"] for c in view["cards"]]


def test_every_summary_section_is_a_card():
    assert set(L.CARDS) == {L.TILES} | {s.key for s in SECTIONS}


def test_a_bid_without_a_layout_gets_the_default(paths):
    v = L.read(paths)
    assert v["saved"] is False and v["hidden"] == [] and keys(v) == list(L.CARDS)
    assert {c["key"]: c["width"] for c in v["cards"]}["dates"] == "full"
    assert {c["key"]: c["width"] for c in v["cards"]}["buyer"] == "half"


def test_a_saved_layout_reads_back(paths):
    L.save(paths, [{"key": "gates", "width": "full"}, {"key": "tiles", "width": "full"}], ["contract", "requirements"])
    v = L.read(paths)
    assert v["saved"] is True and v["hidden"] == ["contract", "requirements"]
    assert v["cards"][:2] == [{"key": "gates", "width": "full"}, {"key": "tiles", "width": "full"}]
    # the cards the page did not name are shown at the end, not lost
    assert set(keys(v)) | set(v["hidden"]) == set(L.CARDS)


def test_a_card_the_app_dropped_is_dropped_and_a_new_one_is_shown(paths):
    write_json(paths.overview, {"cards": [{"key": "gone", "width": "half"}, {"key": "buyer", "width": "wide"}], "hidden": ["dates", "gone"]})
    v = L.read(paths)
    assert "gone" not in keys(v) and v["hidden"] == ["dates"]
    assert v["cards"][0] == {"key": "buyer", "width": "half"}  # an unknown width falls back to the card's default
    assert keys(v)[-1] == "questions"


def test_a_broken_file_reads_as_the_default(paths):
    paths.overview.write_text("not json [")
    assert L.read(paths) == L.default()


def test_reset_forgets_the_layout(paths):
    L.save(paths, [{"key": "buyer", "width": "full"}], [])
    assert L.reset(paths)["saved"] is False and not paths.overview.exists() and L.read(paths)["saved"] is False


@pytest.mark.parametrize(("cards", "hidden", "says"), [
    ([{"key": "nope", "width": "half"}], [], "unknown card nope"),
    ([{"key": "buyer", "width": "half"}], ["buyer"], "card buyer is named twice"),
    ([{"key": "buyer", "width": "wide"}], [], "width must be"),
])
def test_a_bad_layout_is_refused(paths, cards, hidden, says):
    with pytest.raises(BadRequest, match=says):
        L.save(paths, cards, hidden)
    assert not paths.overview.exists()
