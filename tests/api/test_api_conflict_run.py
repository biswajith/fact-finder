"""The agent run behind an answer to a conflict (DECISIONS 9.54): which answers start one, the run the conflict view and the run route
show, and what taking the answer back does to it. The chat model is scripted."""

import asyncio
import sys
from pathlib import Path

import pytest
from apikit import client, create_app, make_services, settings_for
from chatkit import ScriptedChat, call
from ledger_kit import MORE

from fact_extractor.bid.manifest import Bid
from fact_extractor.ledger import Ledger
from fact_extractor.store import Layout

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "chat"))
from test_conflict_runner import Gated  # noqa: E402

BID = "/api/bids/b1"
EDIT = call("edit_fact", "c1", fact_id="f_d2", text="Bids due March 3", reason="decision", values_removed=True)
OPTIONS = [{"label": "Use March 3", "text": "Bids due March 3", "changes": [{"op": "delete", "fact_id": "f_d3"}]},
           {"label": "Keep both", "text": "", "changes": []}]


def make_app(root, model):
    ledger = Ledger(Bid(Layout(root), "b1"))
    conflict = ledger.raise_conflict("Two due dates", "They differ.", ["f_d1", "f_d2"], options=OPTIONS, source="chat")
    return create_app(settings_for(root, compose_effort=None), make_services(root, chat=model)), conflict["id"]


def text_of(root, fact_id):
    return Ledger(Bid(Layout(root), "b1")).state().get(fact_id)["text"]


async def finished(c, cid):
    for _ in range(300):
        run = next(x for x in (await c.get(f"{BID}/conflicts")).json() if x["id"] == cid)["run"]
        if run and run["status"] not in ("queued", "running"):
            return run
        await asyncio.sleep(0.01)
    raise AssertionError("the run did not end")


async def test_own_words_start_a_run_the_view_and_the_run_route_show_it_and_reopen_takes_its_changes_back(root):
    model = ScriptedChat([EDIT], ["Changed [f_d2].\nAPPLIED"])
    app, cid = make_app(root, model)
    async with client(app) as c:
        done = (await c.post(f"{BID}/conflicts/{cid}/answer", json={"options": [1], "text": "Both say March 3 now."})).json()
        assert done["status"] == "resolved" and done["run"]["status"] in ("queued", "running", "applied") and done["run"]["conflict_id"] == cid
        run = await finished(c, cid)
        assert run["status"] == "applied" and run["closing"] == "APPLIED" and len(run["steps"]) == 1 and run["finished_at"]
        assert [e["line"] for e in run["entries"]] == ["Edited fact [f_d2]: Bids due March 3"]
        assert (await c.get(f"{BID}/conflicts/{cid}/runs/{run['run_id']}")).json() == run
        assert (await c.get(f"{BID}/conflicts/{cid}/runs/run_nope")).status_code == 404
        assert (await c.get(f"{BID}/conflicts/k:other/runs/{run['run_id']}")).status_code == 404
        assert text_of(root, "f_d2") == "Bids due March 3"
        back = (await c.post(f"{BID}/conflicts/{cid}/reopen")).json()
        assert back["status"] == "open" and back["run"] is None  # the run belonged to the answer taken back
        assert text_of(root, "f_d2") == "Bids due March 5"


async def test_a_pick_with_changes_starts_a_run_and_keep_and_ask_the_buyer_start_none(root):
    model = ScriptedChat(["Nothing else states it.\nNOT APPLIED: no other fact states March 5"])
    app, cid = make_app(root, model)
    async with client(app) as c:
        kept = (await c.post(f"{BID}/conflicts/{cid}/answer", json={"options": [1]})).json()
        assert kept["status"] == "resolved" and kept["run"] is None and model.chat_calls == []
        await c.post(f"{BID}/conflicts/{cid}/reopen")
        picked = (await c.post(f"{BID}/conflicts/{cid}/answer", json={"options": [0]})).json()
        assert picked["run"] is not None
        run = await finished(c, cid)
        assert (run["status"], run["reason"], run["error"]) == ("not_applied", "no other fact states March 5", "")
        assert len(model.chat_calls) == 1 and "The code already deleted fact [f_d3]" in model.chat_calls[0].messages[-1]["content"]


async def test_taking_the_answer_back_while_the_run_is_going_ends_it_cancelled_and_writes_nothing(root):
    model = Gated([EDIT], ["NOT APPLIED: taken back"])
    app, cid = make_app(root, model)
    async with client(app) as c:
        started = (await c.post(f"{BID}/conflicts/{cid}/answer", json={"text": "Both say March 3 now."})).json()["run"]
        for _ in range(300):
            if model.chat_calls:
                break
            await asyncio.sleep(0.01)
        assert (await c.get(f"{BID}/conflicts/{cid}/runs/{started['run_id']}")).json()["status"] == "running"
        back = (await c.post(f"{BID}/conflicts/{cid}/reopen")).json()
        assert back["run"] is None and back["status"] == "open"
        record = (await c.get(f"{BID}/conflicts/{cid}/runs/{started['run_id']}")).json()
        assert record["status"] == "cancelled" and record["entries"] == []
        model.go.set()
        await asyncio.sleep(0.05)
        assert text_of(root, "f_d2") == "Bids due March 5"
