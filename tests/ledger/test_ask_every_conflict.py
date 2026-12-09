"""Every conflict offers "Ask the buyer", whatever raised it (DECISIONS 7.38, 9.54). Offline, no model."""

import pytest
from ledger_kit import FACTS, make_ledger

from fact_extractor.chat.conflict_runner import wants_run
from fact_extractor.ledger import BadRequest, Conflict, entries

TWO = [{"label": "Keep the date", "text": "a", "changes": []}, {"label": "Flag it", "text": "b", "changes": []}]


@pytest.fixture
def ws(tmp_path):
    return make_ledger(tmp_path, FACTS, [])


def raised(ws):
    return ws.raise_conflict("Which date", "d", ["f_d1"], options=TWO)


def ask_options(c):
    return [i for i, o in enumerate(c["options"]) if o["label"] == "Ask the buyer"]


def test_a_chat_raised_conflict_ends_with_ask_the_buyer(ws):
    c = raised(ws)
    assert [o["label"] for o in c["options"]] == ["Keep the date", "Flag it", "Ask the buyer"]
    assert c["options"][2]["question"] is True and c["options"][2]["changes"] == []
    assert ws.state().conflict(c["id"])["options"] == c["options"]  # also after a replay


def test_asking_the_buyer_keeps_a_raised_conflict_open_and_starts_no_run(ws):
    c = raised(ws)
    assert not wants_run(c, [2], None)
    got = ws.resolve(c["id"], option=2)
    assert got["status"] == "open" and got["resolution"] is None and got["asked"]["label"] == "Ask the buyer"
    assert [e["op"] for e in ws.log() if e["op"] != "raise"] == ["resolve"]  # no change written
    assert ws.resolve(c["id"], option=0)["status"] == "resolved"  # answered later


def test_ask_the_buyer_cannot_be_combined_with_another_pick(ws):
    c = raised(ws)
    with pytest.raises((BadRequest, Conflict)):
        ws.resolve(c["id"], options=[0, 2])
    assert ws.state().conflict(c["id"])["status"] == "open" and ws.state().conflict(c["id"]).get("asked") is None


def test_the_chat_cannot_give_ask_the_buyer_itself(ws):
    with pytest.raises(BadRequest, match="added to every conflict"):
        ws.raise_conflict("Which date", "d", ["f_d1"], options=[*TWO, {"label": "ask the buyer", "text": ""}])


def test_a_conflict_still_needs_two_options_of_its_own(ws):
    with pytest.raises(BadRequest):
        ws.raise_conflict("Which date", "d", ["f_d1"], options=[TWO[0]])


def test_a_stored_raised_conflict_without_it_still_replays(ws):
    old = [{"label": o["label"], "text": o["text"], "citation": None, "changes": []} for o in TWO]
    entry = entries.make("raise", "chat", conflict_id="k_old", fields={"id": "k_old", "kind": "raised", "title": "T", "description": "",
                                                                       "fact_ids": ["f_d1"], "options": old})
    ws._append([entry])
    c = ws.state().conflict("k_old")
    assert [o["label"] for o in c["options"]] == ["Keep the date", "Flag it"]
    assert ws.resolve("k_old", option=1)["status"] == "resolved"
