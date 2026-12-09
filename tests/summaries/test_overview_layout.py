"""The Overview layout of a bid: the default, a saved layout read back, cards added or dropped since, a layout saved
before the columns, and the checks."""

import pytest

from fact_extractor.ledger import BadRequest
from fact_extractor.store.fs import write_json
from fact_extractor.store.layout import BidPaths
from fact_extractor.summaries import layout as L
from fact_extractor.summaries.card_defs import SYSTEM_IDS


@pytest.fixture
def paths(tmp_path):
    return BidPaths(tmp_path)


def keys(view):
    return [k for col in view["columns"] for k in col]


def test_every_system_card_is_in_the_layout():
    assert set(L.CARDS) == set(SYSTEM_IDS)


def test_a_bid_without_a_layout_gets_the_default(paths):
    v = L.read(paths)
    assert v["saved"] is False and v["hidden"] == [] and v["columns"] == [list(L.LEFT), list(L.RIGHT)]
    assert v["columns"][0][0] == "dates" and v["columns"][1][0] == "submission"


def test_a_saved_layout_reads_back(paths):
    L.save(paths, [["gates", "dates"], ["buyer"]], ["contract", "requirements"])
    v = L.read(paths)
    assert v["saved"] is True and v["hidden"] == ["contract", "requirements"]
    assert v["columns"][0][:2] == ["gates", "dates"] and v["columns"][1][0] == "buyer"
    # the cards the page did not name go where there is room, not lost
    assert set(keys(v)) | set(v["hidden"]) == set(L.CARDS)
    assert abs(len(v["columns"][0]) - len(v["columns"][1])) <= 1


def test_a_card_the_app_dropped_is_dropped_and_a_new_one_is_shown(paths):
    write_json(paths.overview, {"columns": [["gone", "buyer"], ["buyer", 3]], "hidden": ["dates", "gone"]})
    v = L.read(paths)
    assert "gone" not in keys(v) and v["hidden"] == ["dates"]
    assert v["columns"][0][0] == "buyer" and keys(v).count("buyer") == 1
    assert set(keys(v)) == set(L.CARDS) - {"dates"}


def test_a_layout_saved_before_the_columns_is_dealt_into_them(paths):
    old = [{"key": "tiles", "width": "full"}, {"key": "buyer", "width": "half"}, {"key": "dates", "width": "full"},
           {"key": "submission", "width": "half"}, {"key": "gates", "width": "half"}]
    write_json(paths.overview, {"cards": old, "hidden": ["questions", "tiles"]})
    v = L.read(paths)
    assert v["saved"] is True and v["hidden"] == ["questions"]
    assert v["columns"][0][:3] == ["buyer", "submission", "scoring"] and v["columns"][1][:2] == ["dates", "gates"]
    assert set(keys(v)) == set(L.CARDS) - {"questions"}


def test_a_broken_file_reads_as_the_default(paths):
    paths.overview.write_text("not json [")
    assert L.read(paths) == L.default()


def test_reset_forgets_the_layout(paths):
    L.save(paths, [["buyer"], []], [])
    assert L.reset(paths)["saved"] is False and not paths.overview.exists() and L.read(paths)["saved"] is False


@pytest.mark.parametrize(("columns", "hidden", "says"), [
    ([["nope"], []], [], "unknown card nope"),
    ([["buyer"], []], ["buyer"], "card buyer is named twice"),
    ([["buyer"], ["buyer"]], [], "card buyer is named twice"),
    ([["buyer"]], [], "two columns"),
])
def test_a_bad_layout_is_refused(paths, columns, hidden, says):
    with pytest.raises(BadRequest, match=says):
        L.save(paths, columns, hidden)
    assert not paths.overview.exists()
