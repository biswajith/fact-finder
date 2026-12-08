"""The `overview` entry of the correction log: its shape, that replay ignores it, and how the Changes page words it."""

import pytest
from ledger_kit import FACTS, make_ledger

from fact_extractor.ledger import BadRequest, entries

HIDE = {"what": "hide", "card": "scoring", "title": "Scoring criteria", "widget_id": "",
        "before": {"col": 0, "at": 3}, "after": {"col": None, "at": None}}


@pytest.fixture
def ws(tmp_path):
    return make_ledger(tmp_path, FACTS)


def row_of(ws, entry):
    return next(r for r in ws.corrections() if r["id"] == entry["id"])


def test_a_change_is_kept_as_an_overview_entry(ws):
    entry = ws.change_overview(HIDE, source="chat")
    assert entry["op"] == "overview" and entry["source"] == "chat" and entry["fields"] == HIDE and entry["id"].startswith("c_")
    assert ws.log()[-1] == entry
    assert ws.change_overview(HIDE, source="ui")["source"] == "ui"


@pytest.mark.parametrize("change, message", [
    ({"what": "rename"}, "what must be one of"),
    ({"what": "hide", "card": "", "title": "x"}, "card and title"),
    ({**HIDE, "title": ""}, "card and title"),
    ({**HIDE, "extra": 1}, "has no extra"),
    ({**HIDE, "before": {"col": 2, "at": 0}}, "before must be a column 0 or 1"),
    ({**HIDE, "before": {"col": 0, "at": -1}}, "before must be a column 0 or 1"),
    ({**HIDE, "before": {"col": 0}}, r"before must be \{col, at\}"),
    ({**HIDE, "after": {"col": True, "at": 0}}, "after must be a column 0 or 1"),
    ({**HIDE, "after": None}, r"after must be \{col, at\}"),
    ({**HIDE, "widget_id": "wg_other"}, "widget_id"),
    ({**HIDE, "what": "add", "widget_id": ""}, "widget_id"),
])
def test_a_wrong_shape_is_refused_and_writes_nothing(ws, change, message):
    before = len(ws.log())
    with pytest.raises(BadRequest, match=message):
        ws.change_overview(change, source="chat")
    assert len(ws.log()) == before


def test_a_bad_source_is_refused(ws):
    with pytest.raises(BadRequest, match="source"):
        ws.change_overview(HIDE, source="robot")


def test_replay_ignores_it_facts_values_and_conflicts_stay(ws):
    before = ws.state()
    ws.change_overview(HIDE, source="chat")
    ws.change_overview({**HIDE, "what": "move", "before": {"col": 0, "at": 3}, "after": {"col": 0, "at": 0}}, source="ui")
    after = ws.state()
    assert after.facts == before.facts and after.conflicts == before.conflicts and after.values == before.values
    assert all(not f["edited"] for f in after.facts)


def test_the_changes_page_words_each_kind(ws):
    said = {
        "hide": ("Overview: Scoring criteria hidden", HIDE),
        "show": ("Overview: Scoring criteria shown", {**HIDE, "what": "show", "before": {"col": None, "at": None}, "after": {"col": 0, "at": 3}}),
        "top": ("Overview: Key dates moved to the top", {**HIDE, "what": "move", "card": "dates", "title": "Key dates", "after": {"col": 0, "at": 0}}),
        "place": ("Overview: Key dates moved to place 3 of the right column",
                  {**HIDE, "what": "move", "card": "dates", "title": "Key dates", "after": {"col": 1, "at": 2}}),
        "add": ("Overview: card 'Insurance levels' added",
                {**HIDE, "what": "add", "card": "wg_0123456789", "title": "Insurance levels", "widget_id": "wg_0123456789",
                 "before": {"col": None, "at": None}, "after": {"col": 0, "at": 4}}),
        "library": ("Overview: library card 'Deadlines' added",
                    {**HIDE, "what": "add_library", "card": "wg_0123456789", "title": "Deadlines", "widget_id": "wg_0123456789",
                     "before": {"col": None, "at": None}, "after": {"col": 1, "at": 4}}),
    }
    for words, change in said.values():
        row = row_of(ws, ws.change_overview(change, source="chat"))
        assert row["description"] == words and row["op"] == "overview" and row["fact_text"] is None and row["undone"] is False
    assert entries.overview_words({"what": "move", "title": "X", "after": {"col": None, "at": None}}) == "Overview: X moved to another place"


def test_undo_runs_the_layout_step_first_and_a_refusal_writes_nothing(ws):
    entry = ws.change_overview(HIDE, source="chat")
    seen = []
    ws.undo(entry["id"], on_overview=seen.append)
    assert seen == [HIDE] and row_of(ws, entry)["undone"] is True

    again = ws.change_overview(HIDE, source="chat")

    def refuse(_record):
        raise RuntimeError("stale")

    with pytest.raises(RuntimeError):
        ws.undo(again["id"], on_overview=refuse)
    assert row_of(ws, again)["undone"] is False
