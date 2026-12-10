"""The Overview's card routes: list, add, edit, reset, delete, write one or all, and the stream of cards being written. The model is
scripted, so no model is called."""

import asyncio
import json

import pytest
from apikit import client, create_app, make_services, settings_for
from apikit_bids import make_app, process_bid, ready_bid
from cardkit import ANSWER, CardChat
from chatkit import NO_COMPOSE
from ledger_kit import MORE, make_bid

from fact_extractor.bid.manifest import Bid
from fact_extractor.matrix import MatrixService
from fact_extractor.outline import fingerprint, gather
from fact_extractor.outline.stored import store_outline
from fact_extractor.store import Layout
from fact_extractor.summaries import card_results as cr
from fact_extractor.summaries.card_defs import SYSTEM_IDS

BID = "/api/bids/b1"


@pytest.fixture
def parts(tmp_path):
    bid = make_bid(tmp_path, MORE)
    root = tmp_path / "runs"
    model = CardChat()
    svc = make_services(root, chat=model, settings=NO_COMPOSE)
    return bid, svc, model, create_app(settings_for(root), svc)


async def cards(c) -> dict:
    return {x["id"]: x for x in (await c.get(f"{BID}/cards")).json()["cards"]}


async def test_the_list_has_the_system_cards_and_the_outline_card_all_not_written(parts):
    _, svc, model, app = parts
    async with client(app) as c:
        r = (await c.get(f"{BID}/cards")).json()
        assert r["busy"] is False and [x["id"] for x in r["cards"]] == [*SYSTEM_IDS, "outline"]
        buyer, outline = r["cards"][0], r["cards"][-1]
        assert (buyer["title"], buyer["kind"], buyer["state"], buyer["edited"], buyer["answer"], buyer["cited"], buyer["cost"]) == (
            "Buyer information", "system", "not written", False, "", [], 0.0)
        assert buyer["prompt"] == cr.card_of(Bid(Layout(svc.layout.root), "b1"), "buyer").prompt and buyer["outline"] is None
        assert (outline["kind"], outline["state"], outline["prompt"], outline["outline"]) == (
            "mirror", "not written", "", {"state": "missing", "outline_id": "", "made": "", "parts": []})
    assert model.chat_calls == []  # nothing runs on open


async def test_writing_a_card_by_hand_queues_it_and_the_list_then_shows_its_answer(parts):
    bid, svc, model, app = parts
    async with client(app) as c:
        gate = asyncio.Event()
        model.answer_gates[cr.card_of(bid, "buyer").prompt] = gate
        r = await c.post(f"{BID}/cards/buyer/write")
        assert r.status_code == 200 and r.json() == {"queued": ["buyer"]}
        mid = (await cards(c))["buyer"]
        assert mid["state"] in ("queued", "running") and mid["reason"] == "by_hand" and (await c.get(f"{BID}/cards")).json()["busy"] is True
        gate.set()
        await svc.cards.wait_idle()
        buyer = (await cards(c))["buyer"]
    assert (buyer["state"], buyer["answer"], buyer["cited"], buyer["unchecked"], buyer["written_reason"], buyer["reason"], buyer["error"]) == (
        "done", ANSWER, ["f_b1"], [], "by_hand", "", "")
    assert buyer["written_at"] and buyer["why_stale"] == []


async def test_write_all_writes_the_cards_that_are_not_fresh_and_a_second_call_writes_none(parts):
    _, svc, model, app = parts
    async with client(app) as c:
        assert (await c.post(f"{BID}/cards/write")).json() == {"queued": list(SYSTEM_IDS)}
        await svc.cards.wait_idle()
        assert {x["state"] for x in (await cards(c)).values() if x["kind"] != "mirror"} == {"done"}
        before = len(model.written)
        assert (await c.post(f"{BID}/cards/write")).json() == {"queued": []}
        await svc.cards.wait_idle()
    assert len(model.written) == before


async def test_a_card_whose_cited_fact_changed_is_stale_with_why_and_is_written_again_on_its_own(parts):
    _, svc, model, app = parts
    svc.cards.debounce = 0.05
    async with client(app) as c:
        await c.post(f"{BID}/cards/write")
        await svc.cards.wait_idle()
        r = await c.patch(f"{BID}/facts/f_b1", json={"text": "Buyer is the City"})
        assert r.status_code == 200
        stale = (await cards(c))["buyer"]
        assert stale["state"] == "stale" and stale["why_stale"] == ["1 cited fact changed: f_b1"] and stale["answer"] == ANSWER
        await asyncio.sleep(0.2)  # the bid is quiet: the debounce ends and the stale cards are queued
        await svc.cards.wait_idle()
        again = (await cards(c))["buyer"]
    assert again["state"] == "done" and again["written_reason"] == "facts_changed" and again["why_stale"] == []


async def test_a_reader_adds_a_card_with_a_title_and_a_prompt_and_it_is_written(parts):
    _, svc, model, app = parts
    async with client(app) as c:
        r = await c.post(f"{BID}/cards", json={"title": "  Our   risks ", "prompt": "List the risks that bear on our price."})
        assert r.status_code == 200
        added = r.json()
        assert added["id"].startswith("rc_") and added["title"] == "Our risks" and added["kind"] == "reader" and added["state"] in ("queued", "running")
        await svc.cards.wait_idle()
        done = (await cards(c))[added["id"]]
        assert done["state"] == "done" and done["written_reason"] == "added" and done["prompt"] == "List the risks that bear on our price."
        assert [k for k in await cards(c)][-2:] == [added["id"], "outline"]
        for bad in ({"title": "", "prompt": "x"}, {"title": "t", "prompt": " "}, {"title": "t" * 81, "prompt": "x"}, {"title": "t", "prompt": "x" * 4001}):
            r = await c.post(f"{BID}/cards", json=bad)
            assert r.status_code == 400 and "a card's" in r.json()["detail"], bad


async def test_editing_a_readers_card_changes_its_title_and_prompt_and_writes_it_again(parts):
    _, svc, model, app = parts
    async with client(app) as c:
        card = (await c.post(f"{BID}/cards", json={"title": "Risks", "prompt": "List the risks."})).json()
        await svc.cards.wait_idle()
        r = await c.patch(f"{BID}/cards/{card['id']}", json={"title": "Price risks", "prompt": "List the risks to our price."})
        assert r.status_code == 200 and r.json()["title"] == "Price risks" and r.json()["state"] in ("queued", "running")
        await svc.cards.wait_idle()
        got = (await cards(c))[card["id"]]
        assert (got["prompt"], got["written_reason"]) == ("List the risks to our price.", "prompt_edited")
        again = await c.patch(f"{BID}/cards/{card['id']}", json={"title": "Risks to price"})  # a title alone writes nothing
        assert again.status_code == 200 and again.json()["state"] == "done"
        assert (await c.patch(f"{BID}/cards/{card['id']}", json={})).status_code == 400
        assert (await c.patch(f"{BID}/cards/nope", json={"prompt": "x"})).status_code == 404


async def test_a_system_card_takes_the_bids_own_prompt_and_reset_goes_back(parts):
    bid, svc, model, app = parts
    shipped = cr.card_of(bid, "dates").prompt
    async with client(app) as c:
        await c.post(f"{BID}/cards/dates/write")
        await svc.cards.wait_idle()
        r = await c.patch(f"{BID}/cards/dates", json={"prompt": "Only the dates of the evaluation."})
        got = r.json()
        assert got["edited"] is True and got["prompt"] == "Only the dates of the evaluation." and got["state"] in ("queued", "running")
        await svc.cards.wait_idle()
        assert (await cards(c))["dates"]["written_reason"] == "prompt_edited"
        r = await c.post(f"{BID}/cards/dates/reset")
        assert r.json()["edited"] is False and r.json()["prompt"] == shipped
        await svc.cards.wait_idle()
        assert (await cards(c))["dates"]["state"] == "done"
        assert (await c.post(f"{BID}/cards/dates/reset")).json()["state"] == "done"  # nothing to reset: nothing written again
        t = await c.patch(f"{BID}/cards/dates", json={"title": "Dates"})
        assert t.status_code == 400 and "a system card's title cannot change" in t.json()["detail"]
        assert (await c.post(f"{BID}/cards", json={"title": "x", "prompt": "y"})).status_code == 200
        r = await c.post(f"{BID}/cards/rc_nope/reset")
        assert r.status_code == 404


async def test_the_page_logs_a_prompt_change_and_a_reset_and_the_changes_page_undoes_them(parts):
    bid, svc, model, app = parts
    shipped = cr.card_of(bid, "dates").prompt
    async with client(app) as c:
        await c.patch(f"{BID}/cards/dates", json={"prompt": "Only the dates of the evaluation."})
        await svc.cards.wait_idle()
        await c.patch(f"{BID}/cards/dates", json={"prompt": "Only the dates of the evaluation."})  # the same wording: nothing to log
        await svc.cards.wait_idle()
        await c.post(f"{BID}/cards/dates/reset")
        await svc.cards.wait_idle()
        await c.post(f"{BID}/cards/dates/reset")  # no wording of its own: nothing to log
        changes = [x for x in (await c.get(f"{BID}/changes")).json() if x["description"].startswith("Overview: ")]
        title = cr.card_of(bid, "dates").title
        assert sorted(x["description"] for x in changes) == sorted([f"Overview: {title} question changed",
                                                                    f"Overview: {title} question reset to the shipped one"])
        reset = next(x for x in changes if "reset" in x["description"])
        edit = next(x for x in changes if "changed" in x["description"])
        assert (await c.post(f"{BID}/changes/{edit['id']}/undo")).status_code == 409  # the reset came after it
        assert (await c.post(f"{BID}/changes/{reset['id']}/undo")).status_code == 200
        assert (await cards(c))["dates"]["prompt"] == "Only the dates of the evaluation."
        assert (await c.post(f"{BID}/changes/{edit['id']}/undo")).status_code == 200
        assert cr.card_of(bid, "dates").prompt == shipped
        await svc.cards.wait_idle()


async def test_reset_is_for_a_system_card_only(parts):
    _, svc, model, app = parts
    async with client(app) as c:
        card = (await c.post(f"{BID}/cards", json={"title": "Risks", "prompt": "List the risks."})).json()
        r = await c.post(f"{BID}/cards/{card['id']}/reset")
        assert r.status_code == 400 and "only a system card" in r.json()["detail"]
        await svc.cards.wait_idle()


async def test_delete_removes_a_readers_card_and_its_answer_and_refuses_a_system_card(parts):
    _, svc, model, app = parts
    async with client(app) as c:
        card = (await c.post(f"{BID}/cards", json={"title": "Risks", "prompt": "List the risks."})).json()
        await svc.cards.wait_idle()
        assert (await c.delete(f"{BID}/cards/{card['id']}")).json() == {"ok": True}
        assert card["id"] not in await cards(c)
        assert (await c.delete(f"{BID}/cards/{card['id']}")).status_code == 404
        r = await c.delete(f"{BID}/cards/buyer")
        assert r.status_code == 400 and "a system card and cannot be deleted" in r.json()["detail"]
        assert "buyer" in await cards(c)


async def test_deleting_a_card_that_is_being_written_stops_it(parts):
    bid, svc, model, app = parts
    async with client(app) as c:
        card = (await c.post(f"{BID}/cards", json={"title": "Risks", "prompt": "List the risks."})).json()
        model.answer_gates["List the risks."] = asyncio.Event()
        for _ in range(60):
            await asyncio.sleep(0)
        assert (await cards(c))[card["id"]]["state"] == "running"
        assert (await c.delete(f"{BID}/cards/{card['id']}")).status_code == 200
        await svc.cards.wait_idle()
    assert card["id"] not in cr.read_all(bid) and not svc.cards.busy(bid)


async def test_the_outline_card_cannot_be_written_edited_or_deleted_and_an_unknown_card_is_404(parts):
    _, svc, model, app = parts
    async with client(app) as c:
        r = await c.post(f"{BID}/cards/outline/write")
        assert r.status_code == 400 and "never written" in r.json()["detail"]
        assert (await c.patch(f"{BID}/cards/outline", json={"prompt": "x"})).status_code == 400
        assert (await c.delete(f"{BID}/cards/outline")).status_code == 400
        assert (await c.post(f"{BID}/cards/nope/write")).status_code == 404
        assert (await c.post(f"{BID}/cards/write")).json()["queued"] == list(SYSTEM_IDS)  # write-all leaves the outline out
        await svc.cards.wait_idle()


async def test_the_outline_card_shows_the_latest_outline_and_whether_the_bid_changed_since(parts):
    bid, svc, model, app = parts
    view = MatrixService(svc.holder.model).view(svc.ledgers.of(bid))
    built = fingerprint(gather(bid, svc.ledgers.of(bid), view), view)
    record = {"about": "Bid A", "created": "2026-12-06T10:00:00+00:00", "built_from": built, "parts": [
        {"key": "S1", "title": "Service", "kind": "section", "proposed": False, "returned_as": [], "items": ["R1", "R2"], "rules": []},
        {"key": "S2", "title": "Case studies", "kind": "section", "proposed": True, "returned_as": [], "items": [], "rules": []}],
        "items": [], "questions": [], "answers": [], "repair": None, "faults": [], "markdown": "# Outline\n"}
    oid = store_outline(bid.paths, record)["id"]
    async with client(app) as c:
        outline = (await cards(c))["outline"]["outline"]
        assert outline == {"state": "done", "outline_id": oid, "made": "2026-12-06T10:00:00+00:00", "parts": [
            {"key": "S1", "title": "Service", "kind": "section", "proposed": False, "items": 2},
            {"key": "S2", "title": "Case studies", "kind": "section", "proposed": True, "items": 0}]}
        assert (await cards(c))["outline"]["state"] == "not written"
        await c.patch(f"{BID}/facts/f_r1", json={"text": "Vendor must keep 12/5 support"})
        assert (await cards(c))["outline"]["outline"]["state"] == "stale"


async def test_the_stream_with_nothing_running_is_empty_and_ends(parts):
    _, svc, model, app = parts
    async with client(app) as c:
        r = await c.get(f"{BID}/overview/stream")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream") and r.text == ""


def parse(body: str) -> list[dict]:
    return [json.loads(line[6:]) for line in body.splitlines() if line.startswith("data: ")]


async def test_a_page_that_joins_late_gets_the_buffer_of_each_running_card_then_the_live_events(parts):
    bid, svc, model, app = parts
    gate = asyncio.Event()
    model.answer_gates[cr.card_of(bid, "buyer").prompt] = gate
    async with client(app) as c:
        await c.post(f"{BID}/cards/buyer/write")
        for _ in range(80):
            await asyncio.sleep(0)  # the planner has answered: the plan event is buffered, the writing call waits
        joined = asyncio.ensure_future(c.get(f"{BID}/overview/stream"))
        while not svc.cards.watchers(bid):
            await asyncio.sleep(0)
        assert not joined.done()  # it waits for the live events
        gate.set()
        body = (await joined).text
    events = parse(body)
    assert events[0] == {"type": "card", "card_id": "buyer", "state": "running", "reason": "by_hand"}
    inner = [e["event"]["type"] for e in events if e["type"] == "event"]
    assert inner[0] == "progress" and inner[-1] == "done" and "text" in inner  # the buffered plan first, then the live text and the end
    assert all(e["card_id"] == "buyer" and e["run_id"].startswith("run_") for e in events if e["type"] == "event")
    assert events[-1] == {"type": "card", "card_id": "buyer", "state": "done", "reason": "by_hand"}
    done = next(e["event"] for e in events if e["type"] == "event" and e["event"]["type"] == "done")
    assert done["message"]["text"] == ANSWER


async def test_a_queued_card_is_in_the_replay_with_its_state_only(parts):
    bid, svc, model, app = parts
    svc.cards.per_bid = 1
    gate = asyncio.Event()
    model.answer_gates[cr.card_of(bid, "buyer").prompt] = gate
    async with client(app) as c:
        await c.post(f"{BID}/cards/write")
        for _ in range(80):
            await asyncio.sleep(0)
        joined = asyncio.ensure_future(c.get(f"{BID}/overview/stream"))
        while not svc.cards.watchers(bid):
            await asyncio.sleep(0)
        gate.set()
        events = parse((await joined).text)
    states = [(e["card_id"], e["state"]) for e in events if e["type"] == "card"]
    assert states[:len(SYSTEM_IDS)] == [("buyer", "running"), *[(i, "queued") for i in SYSTEM_IDS[1:]]]  # the replay: one line for each waiting card
    assert {i for i, s in states if s == "done"} == set(SYSTEM_IDS)


async def test_deleting_the_bid_stops_its_cards(parts):
    bid, svc, model, app = parts
    model.answer_gates[cr.card_of(bid, "buyer").prompt] = asyncio.Event()
    async with client(app) as c:
        await c.post(f"{BID}/cards/buyer/write")
        for _ in range(60):
            await asyncio.sleep(0)
        assert svc.cards.busy(bid)
        assert (await c.delete(BID)).status_code == 200
        await asyncio.sleep(0.01)
        assert not svc.cards.busy(bid) and not bid.folder.exists()


async def test_the_dev_report_lists_what_each_card_cost(parts):
    bid, svc, model, app = parts
    async with client(app) as c:
        await c.post(f"{BID}/cards/buyer/write")
        await svc.cards.wait_idle()
        saved = cr.read_result(bid, "buyer")
        cr.save_result(bid, "buyer", cr.CardResult(**{**saved.__dict__, "cost": 0.0123456789}))
        cr.save_result(bid, "dates", cr.CardResult(**{**saved.__dict__, "cost": 0.01, "run_id": "run_x", "reason": "after_read"}))
        r = (await c.get(f"{BID}/report")).json()
    assert r["cards"] == [{"card": "buyer", "written_at": saved.finished_at, "reason": "by_hand", "cost_usd": 0.012346, "error": ""},
                          {"card": "dates", "written_at": saved.finished_at, "reason": "after_read", "cost_usd": 0.01, "error": ""}]
    assert r["cards_cost_usd"] == 0.022346


async def test_after_a_bid_is_read_its_cards_are_written_on_the_servers_loop_and_the_job_is_done_at_once(tmp_path):
    model = CardChat()
    model.hold = asyncio.Event()  # no card can finish while the test looks at the job
    app = make_app(tmp_path / "runs", chat=model, settings=NO_COMPOSE)
    svc = app.state.services
    async with client(app) as c:
        await ready_bid(c)
        job = await process_bid(c, "ulster", votes=1)
        assert job["status"] == "done"
        bid = Bid(svc.layout, "ulster")
        assert svc.cards.busy(bid) and (await c.get("/api/bids/ulster/cards")).json()["busy"] is True  # the cards go on after the job
        model.hold.set()
        await svc.cards.wait_idle()
        got = await cards_of(c, "ulster")
    assert {i: x["state"] for i, x in got.items() if x["kind"] != "mirror"} == {i: "done" for i in SYSTEM_IDS}
    assert {x["written_reason"] for i, x in got.items() if x["kind"] != "mirror"} == {"after_read"}


async def cards_of(c, bid: str) -> dict:
    return {x["id"]: x for x in (await c.get(f"/api/bids/{bid}/cards")).json()["cards"]}
