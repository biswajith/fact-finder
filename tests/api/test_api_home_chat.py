"""The Bids page's chat routes: one message as a stream, the conversation, and clearing it. The chat model is scripted."""

from apikit import client, create_app, make_services, settings_for
from apikit_facts import events_of
from chatkit import ScriptedChat
from ledger_kit import MORE, make_bid

from fact_extractor.bid.manifest import Bid
from fact_extractor.chat.actingas import NO_ROLE, acting_as_note
from fact_extractor.store import Layout

ROOT_ONLY = "/api/chat"


def app_with(tmp_path, *turns, bids=("alpha", "beta")):
    for name in bids:
        make_bid(tmp_path, MORE, name=name)
    root = tmp_path / "runs"
    model = ScriptedChat(*turns)
    app = create_app(settings_for(root, compose_effort=None, chat_breakdown=False), make_services(root, chat=model))
    return app, model, root


async def test_a_message_with_no_bid_streams_text_and_ends_with_done(tmp_path):
    app, model, _ = app_with(tmp_path, ["Hello ", "there."])
    async with client(app) as c:
        r = await c.post(ROOT_ONLY, json={"message": "  hi  "})
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
        assert r.headers["cache-control"] == "no-cache" and r.headers["x-accel-buffering"] == "no"
        ev = events_of(r.text)
        assert [e["type"] for e in ev][-1] == "done" and "".join(e["delta"] for e in ev if e["type"] == "text") == "Hello there."
        assert ev[-1]["message"]["text"] == "Hello there." and ev[-1]["message"]["context"] == []
    assert len(model.chat_calls) == 1


async def test_the_conversation_keeps_the_bids_each_message_was_about_and_delete_clears_it(tmp_path):
    app, _, _ = app_with(tmp_path, ["One."], ["Two."])
    async with client(app) as c:
        assert (await c.get(ROOT_ONLY)).json() == []
        await c.post(ROOT_ONLY, json={"message": "all of them"})
        await c.post(ROOT_ONLY, json={"message": "alpha only", "context": ["alpha"]})
        got = (await c.get(ROOT_ONLY)).json()
        assert [(m["role"], m["context"]) for m in got] == [("user", []), ("assistant", []), ("user", ["alpha"]), ("assistant", ["alpha"])]
        assert got[0]["text"] == "all of them"
        assert (await c.delete(ROOT_ONLY)).json() == {"ok": True}
        assert (await c.get(ROOT_ONLY)).json() == []


async def test_the_bids_own_chat_is_not_touched(tmp_path):
    app, _, _ = app_with(tmp_path, ["Home answer."], ["Bid answer."])
    async with client(app) as c:
        await c.post(ROOT_ONLY, json={"message": "home question"})
        r = await c.post("/api/bids/alpha/chat", json={"message": "bid question"})
        assert r.status_code == 200
        assert [m["text"] for m in (await c.get("/api/bids/alpha/chat")).json()] == ["bid question", "Bid answer."]
        assert [m["text"] for m in (await c.get(ROOT_ONLY)).json()] == ["home question", "Home answer."]
        await c.delete(ROOT_ONLY)
        assert len((await c.get("/api/bids/alpha/chat")).json()) == 2


async def test_a_bad_message_or_context_is_refused_before_the_model_is_called(tmp_path):
    names = [f"bid{i}" for i in range(6)]
    app, model, _ = app_with(tmp_path, bids=("alpha", *names))
    async with client(app) as c:
        for body, detail in [({"message": "  "}, "message must not be empty"),
                             ({"message": "x", "context": ["alpha", "alpha"]}, "a bid may be named only once in the context"),
                             ({"message": "x", "context": names}, "the context may name at most 5 bids"),
                             ({"message": "x", "context": "alpha"}, None), ({"context": []}, None)]:
            r = await c.post(ROOT_ONLY, json=body)
            assert r.status_code == 400, body
            if detail:
                assert r.json()["detail"] == detail
        assert model.chat_calls == []
        assert (await c.get(ROOT_ONLY)).json() == []  # nothing was stored either


async def test_an_unknown_bid_in_the_context_is_404(tmp_path):
    app, model, _ = app_with(tmp_path)
    async with client(app) as c:
        for bad in ("nope", "..", "A B"):
            r = await c.post(ROOT_ONLY, json={"message": "x", "context": ["alpha", bad]})
            assert r.status_code == 404, bad
        assert (await c.get(ROOT_ONLY)).json() == []
    assert model.chat_calls == []


async def test_a_bid_being_read_is_409_and_named(tmp_path):
    app, model, root = app_with(tmp_path, ["Alpha is fine."], bids=("alpha",))
    make_bid(tmp_path, MORE, name="beta", documents=[{"no": 1, "doc_id": "d", "file": "1_d.pdf", "file_name": "d.pdf", "status": "extracting"}])
    m = Bid(Layout(root), "beta").manifest()
    async with client(app) as c:
        r = await c.post(ROOT_ONLY, json={"message": "x", "context": ["alpha", "beta"]})
        assert r.status_code == 409 and r.json()["detail"] == f"{m.name} is still being read"
        assert (await c.post(ROOT_ONLY, json={"message": "x", "context": ["alpha"]})).status_code == 200


async def test_a_bid_with_a_running_job_is_409(tmp_path):
    app, model, _ = app_with(tmp_path)
    import threading

    release = threading.Event()
    app.state.services.jobs.submit("alpha", lambda say: (release.wait(5), None)[1])  # type: ignore[arg-type,return-value]
    try:
        async with client(app) as c:
            r = await c.post(ROOT_ONLY, json={"message": "x", "context": ["alpha"]})
            assert r.status_code == 409 and r.json()["detail"].endswith("is still being read")
    finally:
        release.set()
    assert model.chat_calls == []


async def test_the_role_picked_under_acting_as_reaches_the_model_and_none_means_no_role(tmp_path):
    app, model, _ = app_with(tmp_path, ["One."], ["Two."])
    async with client(app) as c:
        await c.post(ROOT_ONLY, json={"message": "mine?", "acting_as": "CFO"})
        await c.post(ROOT_ONLY, json={"message": "mine?"})
    assert [call[-2]["content"] for call in model.seen] == [acting_as_note("CFO"), NO_ROLE]
