"""The Overview cards behind a conflict's answer (F10 WP6): the answer route queues the cards it made stale at once, the conflict view
lists them with where each stands, the card says which conflict it was rewritten for, and a take back writes them again. Scripted."""

import sys
from pathlib import Path

from apikit import client, create_app, make_services, settings_for
from chatkit import NO_COMPOSE
from ledger_kit import MORE, make_bid

from fact_extractor.bid.manifest import Bid
from fact_extractor.ledger import Ledger
from fact_extractor.store import Layout
from fact_extractor.summaries import card_results as cr

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "chat"))
from test_card_conflict import CITES_D3, OPTIONS, BothChat  # noqa: E402

BID = "/api/bids/b1"


async def test_an_answer_rewrites_the_stale_cards_the_conflict_lists_them_and_a_take_back_writes_them_again(tmp_path):
    bid = make_bid(tmp_path, MORE)
    root = tmp_path / "runs"
    model = BothChat({cr.card_of(bid, "buyer").prompt: CITES_D3})
    svc = make_services(root, chat=model, settings=NO_COMPOSE)
    cid = Ledger(Bid(Layout(root), "b1")).raise_conflict("Two due dates", "They differ.", ["f_d1", "f_d2"], options=OPTIONS, source="chat")["id"]
    async with client(create_app(settings_for(root), svc)) as c:
        await c.post(f"{BID}/cards/write")
        await svc.cards.wait_idle()
        open_one = next(x for x in (await c.get(f"{BID}/conflicts")).json() if x["id"] == cid)
        assert open_one["cards"] == []
        done = (await c.post(f"{BID}/conflicts/{cid}/answer", json={"options": [1]})).json()  # keeps both: changes nothing, no card is stale
        assert done["cards"] == [] and svc.cards.rewriting(Bid(Layout(root), "b1"), cid) == []
        await c.post(f"{BID}/conflicts/{cid}/reopen")
        answered = (await c.post(f"{BID}/conflicts/{cid}/answer", json={"options": [0]})).json()  # deletes f_d3
        assert [x["id"] for x in answered["cards"]] == ["buyer"] and answered["cards"][0]["title"] == "Buyer information"
        assert answered["cards"][0]["state"] in ("queued", "running", "done")
        await svc.cards.wait_idle()
        await svc.conflict_runs.wait_idle()
        await svc.cards.wait_idle()
        listed = next(x for x in (await c.get(f"{BID}/conflicts")).json() if x["id"] == cid)
        assert [(x["id"], x["state"]) for x in listed["cards"]] == [("buyer", "done")]
        card = next(x for x in (await c.get(f"{BID}/cards")).json()["cards"] if x["id"] == "buyer")
        assert (card["written_reason"], card["conflict_id"], card["conflict_title"]) == ("conflict_answered", cid, "Two due dates")
        back = (await c.post(f"{BID}/conflicts/{cid}/reopen")).json()
        assert back["status"] == "open" and back["cards"] == []
        await svc.cards.wait_idle()
        assert cr.read_result(Bid(Layout(root), "b1"), "buyer").conflict_id == cid
