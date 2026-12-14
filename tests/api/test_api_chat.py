"""The chat routes of a bid: one message as a stream of events, the conversation, and the session logs."""

from apikit import client, create_app, make_services, settings_for
from apikit_facts import events_of
from chatkit import ScriptedChat, call, ctx_of, summaries, timed_session, use

from fact_extractor.bid.manifest import Bid
from fact_extractor.chat.actingas import NO_ROLE, acting_as_note
from fact_extractor.chat import ChatStore
from fact_extractor.llm import ModelUnavailable
from fact_extractor.store import Layout

BID = "/api/bids/b1"


def app_with(root, *turns):
    """An app whose chat model plays `turns` (and makes no compose call after a tool round), and that model."""
    model = ScriptedChat(*turns)
    return create_app(settings_for(root, compose_effort=None), make_services(root, chat=model)), model


async def say(c, message="hi"):
    r = await c.post(f"{BID}/chat", json={"message": message})
    assert r.status_code == 200, r.text
    return events_of(r.text)


async def test_chat_stream_format_and_history(root):
    app, model = app_with(root, [call("edit_fact", fact_id="f_d1", text="Bids due March 5", reason="customer")], ["Changed ", "[f_d1]."])
    async with client(app) as c:
        r = await c.post(f"{BID}/chat", json={"message": "The deadline is 5 March"})
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
        assert r.headers["cache-control"] == "no-cache" and r.headers["x-accel-buffering"] == "no"
        ev = events_of(r.text)
        assert [e["type"] for e in ev] == ["tool", "changed", "text", "text", "done"]
        assert ev[0] == {"type": "tool", "name": "edit_fact", "label": "Changed fact f_d1", "ok": True}
        assert [e["delta"] for e in ev if e["type"] == "text"] == ["Changed ", "[f_d1]."]
        assert ev[-1]["message"]["text"] == "Changed [f_d1]."
        hist = (await c.get(f"{BID}/chat")).json()
        assert [m["role"] for m in hist] == ["user", "assistant"] and hist[0]["text"] == "The deadline is 5 March"
        assert hist[1]["text"] == "Changed [f_d1]." and hist[1]["tools"][0]["ok"] is True
        corr = (await c.get(f"{BID}/changes")).json()
        assert corr[0]["source"] == "chat" and corr[0]["fact_text"] == "Bids due March 5"
        assert (await c.get(f"{BID}/facts/f_d1")).json()["text"] == "Bids due March 5"
        assert (await c.delete(f"{BID}/chat")).json() == {"ok": True}
        assert (await c.get(f"{BID}/chat")).json() == []
        assert len((await c.get(f"{BID}/changes")).json()) == 1  # the changes stay
    assert len(model.chat_calls) == 2


async def test_each_event_is_one_data_line(root):
    app, _ = app_with(root, ["one ", "two"])
    async with client(app) as c:
        r = await c.post(f"{BID}/chat", json={"message": "hi"})
        assert r.text.count("\n\n") == len(events_of(r.text))
        assert all(line.startswith("data: ") for line in r.text.strip().split("\n\n"))
        assert events_of(r.text)[-1]["type"] == "done"


async def test_a_message_that_changes_nothing_streams_text_then_done(root):
    app, _ = app_with(root, ["Nothing to change."])
    async with client(app) as c:
        ev = await say(c, "What is due?")
        assert [e["type"] for e in ev] == ["text", "done"] and ev[-1]["message"]["text"] == "Nothing to change."
        assert (await c.get(f"{BID}/changes")).json() == []


async def test_history_keeps_every_turn_in_order(root):
    app, _ = app_with(root, ["first answer"], ["second answer"])
    async with client(app) as c:
        await say(c, "one")
        await say(c, "two")
        hist = (await c.get(f"{BID}/chat")).json()
        assert [(m["role"], m["text"]) for m in hist] == [("user", "one"), ("assistant", "first answer"),
                                                          ("user", "two"), ("assistant", "second answer")]
        assert len((await c.get(f"{BID}/chat/sessions")).json()) == 1  # one session, two turns
        assert (await c.get(f"{BID}/chat/sessions")).json()[0]["turns"] == 2


async def test_the_message_is_trimmed(root):
    app, _ = app_with(root, ["ok"])
    async with client(app) as c:
        await say(c, "  hello there \n")
        assert (await c.get(f"{BID}/chat")).json()[0]["text"] == "hello there"


async def test_empty_message_is_400(root):
    app, model = app_with(root, ["never"])
    async with client(app) as c:
        r = await c.post(f"{BID}/chat", json={"message": "  "})
        assert r.status_code == 400 and r.json() == {"detail": "message must not be empty"}
        assert (await c.post(f"{BID}/chat", json={"message": ""})).status_code == 400
        assert (await c.post(f"{BID}/chat", json={"message": "\n\t"})).status_code == 400
        assert (await c.post(f"{BID}/chat", json={})).status_code == 400  # message is required
        assert (await c.post(f"{BID}/chat", json={"message": 5})).status_code == 400
        assert (await c.post(f"{BID}/chat", json={"message": "hi", "run": "x"})).status_code == 400  # a field it does not know
        assert (await c.post(f"{BID}/chat")).status_code == 400
        assert (await c.get(f"{BID}/chat")).json() == []  # nothing was said
    assert model.chat_calls == []  # and the model was not asked


async def test_chat_without_an_api_key_streams_an_error_then_done(root):
    app, _ = app_with(root, ModelUnavailable("OPENAI_API_KEY is not set"))
    async with client(app) as c:
        r = await c.post(f"{BID}/chat", json={"message": "hi"})
        assert r.status_code == 200
        ev = events_of(r.text)
        assert ev[0] == {"type": "error", "message": "OPENAI_API_KEY is not set"} and ev[-1]["type"] == "done"
        assert [e["type"] for e in ev] == ["error", "done"]
        assert (await c.get(f"{BID}/changes")).json() == []
        assert (await c.get(f"{BID}/cards")).status_code == 200  # the rest of the app works


async def test_a_model_that_breaks_streams_an_error_then_done(root):
    app, _ = app_with(root, RuntimeError("boom"))
    async with client(app) as c:
        ev = await say(c, "hi")
        assert ev[0]["type"] == "error" and "boom" in ev[0]["message"] and ev[-1]["type"] == "done"


async def test_a_tool_that_is_refused_is_reported_and_the_turn_goes_on(root):
    app, _ = app_with(root, [call("edit_fact", fact_id="nope", text="x", reason="r")], ["I could not find it."])
    async with client(app) as c:
        ev = await say(c, "change nope")
        tool = [e for e in ev if e["type"] == "tool"][0]
        assert tool["name"] == "edit_fact" and tool["ok"] is False
        assert ev[-1]["type"] == "done" and ev[-1]["message"]["text"] == "I could not find it."
        assert (await c.get(f"{BID}/changes")).json() == []


# --- the sessions ----------------------------------------------------------------------------------------------------


async def test_chat_sessions_api(root):
    app, _ = app_with(root, ["hello"])
    async with client(app) as c:
        assert (await c.get(f"{BID}/chat/sessions")).json() == []
        await say(c)
        sessions = (await c.get(f"{BID}/chat/sessions")).json()
        assert len(sessions) == 1 and sessions[0]["current"] and sessions[0]["turns"] == 1
        assert set(sessions[0]) == {"session_id", "started", "run", "turns", "totals", "faults", "current"}
        assert set(sessions[0]["totals"]) >= {"seconds"} and all(isinstance(v, (int, float)) for v in sessions[0]["totals"].values())
        sid = sessions[0]["session_id"]
        r = (await c.get(f"{BID}/chat/sessions/{sid}")).json()
        assert set(r) == {"session", "events"} and r["session"]["session_id"] == sid
        assert [e["event"] for e in r["events"]] == ["user_message", "llm_call", "assistant_message", "turn_end"]
        assert (await c.get(f"{BID}/chat/sessions/s_000000000000")).status_code == 404
        assert (await c.get(f"{BID}/chat/sessions/..%2F..")).status_code == 404
        assert (await c.get(f"{BID}/chat/sessions/%2e%2e")).status_code == 404
        assert (await c.get(f"{BID}/chat/sessions/x" + "y" * 200)).status_code == 404


async def test_a_cleared_chat_keeps_its_session_log_and_starts_a_new_session(root):
    app, _ = app_with(root, ["a"], ["b"])
    async with client(app) as c:
        await say(c, "one")
        first = (await c.get(f"{BID}/chat/sessions")).json()[0]["session_id"]
        await c.delete(f"{BID}/chat")
        await say(c, "two")
        sessions = (await c.get(f"{BID}/chat/sessions")).json()
        assert len(sessions) == 2 and [s["current"] for s in sessions] == [True, False]  # newest first
        assert sessions[1]["session_id"] == first
        assert [m["text"] for m in (await c.get(f"{BID}/chat")).json()] == ["two", "b"]


async def test_delete_chat_sessions_api(root):
    app, _ = app_with(root, ["a"], ["b"])
    async with client(app) as c:
        await say(c)
        sid = (await c.get(f"{BID}/chat/sessions")).json()[0]["session_id"]
        r = await c.delete(f"{BID}/chat/sessions/{sid}")
        assert r.json() == {"ok": True, "deleted": [sid], "chat_cleared": True}  # it was the current session
        assert (await c.get(f"{BID}/chat")).json() == []
        assert (await c.delete(f"{BID}/chat/sessions/{sid}")).status_code == 404
        assert (await c.get(f"{BID}/chat/sessions/{sid}")).status_code == 404
        await say(c, "again")
        r = await c.delete(f"{BID}/chat/sessions")
        assert r.status_code == 200 and len(r.json()["deleted"]) == 1 and r.json()["ok"] is True and r.json()["chat_cleared"] is True
        assert (await c.get(f"{BID}/chat/sessions")).json() == []
        assert (await c.get(f"{BID}/chat")).json() == []


async def test_deleting_an_old_session_leaves_the_current_chat(root):
    app, _ = app_with(root, ["a"], ["b"])
    async with client(app) as c:
        await say(c, "one")
        old = (await c.get(f"{BID}/chat/sessions")).json()[0]["session_id"]
        await c.delete(f"{BID}/chat")
        await say(c, "two")
        r = await c.delete(f"{BID}/chat/sessions/{old}")
        assert r.json() == {"ok": True, "deleted": [old], "chat_cleared": False}
        assert [m["text"] for m in (await c.get(f"{BID}/chat")).json()] == ["two", "b"]
        assert len((await c.get(f"{BID}/chat/sessions")).json()) == 1


async def test_delete_all_sessions_when_there_are_none(root):
    app, _ = app_with(root)
    async with client(app) as c:
        r = await c.delete(f"{BID}/chat/sessions")
        assert r.status_code == 200 and r.json()["deleted"] == []


async def test_clear_an_empty_chat_is_ok(c):
    assert (await c.delete(f"{BID}/chat")).json() == {"ok": True}
    assert (await c.get(f"{BID}/chat")).json() == []


async def test_a_writeup_the_chat_wrote_is_served_without_its_wording_record(root):
    import json as _json

    from fact_extractor.bid.manifest import Bid
    from fact_extractor.llm import Scripted
    from fact_extractor.store import Layout
    from fact_extractor.summaries.writeup import Ask, write_up

    plan = {"title": "T", "sections": [{"heading": "Scope", "show": [], "takeaway": "",
                                        "claims": [{"statement": "Proposals are due 2027-03-03.", "fact_ids": ["f_1"]}]}]}
    written = {"title": "T", "sections": [{"heading": "Scope", "text": "Proposals are due 2027-03-03."}]}
    facts = [{"fact_id": "f_1", "category": "D", "text": "Proposals are due 2027-03-03.", "doc_no": 1, "citations": []}]
    model = Scripted(completions=[_json.dumps(plan), _json.dumps(written)])
    out = await write_up(model, Bid(Layout(root), "b1").paths, Ask("the dates", facts, lambda no: []))
    assert out["prompt"]  # stored with the write-up
    app, _ = app_with(root)
    async with client(app) as c:
        got = await c.get(f"{BID}/chat/writeups/{out['id']}")
        assert got.status_code == 200 and "prompt" not in got.json() and got.json()["title"] == "T"


async def test_a_stored_writeup_is_served_as_checked_and_an_unknown_one_is_not(root):
    from fact_extractor.bid.manifest import Bid
    from fact_extractor.store import Layout, write_json

    stored = {"id": "w_0123456789", "about": "the bid", "title": "The bid", "created": "2026-12-02T10:00:00+00:00",
              "sections": [{"heading": "Scope", "text": "Text.", "fact_ids": ["f_r1"], "checked": True,
                            "exhibits": [{"kind": "table", "doc_no": 1, "label": "Table 2", "row": "p8.t1r1"}]}],
              "checks": {"facts": 1, "claims": 1, "dropped": 0, "confirmed": 0, "corrected": 0, "unchecked": 0, "from_pictures": 0}}
    write_json(Bid(Layout(root), "b1").paths.writeup("w_0123456789"), stored)
    app, _ = app_with(root)
    async with client(app) as c:
        got = await c.get(f"{BID}/chat/writeups/w_0123456789")
        assert got.status_code == 200 and got.json()["sections"][0]["exhibits"][0] == {**stored["sections"][0]["exhibits"][0], "picture": ""}
        assert (await c.get(f"{BID}/chat/writeups/w_9999999999")).status_code == 404
        assert (await c.get(f"{BID}/chat/writeups/..%2Fbid")).status_code == 404


async def test_a_chart_the_chat_drew_is_served_as_stored_and_an_unknown_one_is_not(root):
    from fact_extractor.api.wire import ChartView
    from fact_extractor.bid.manifest import Bid
    from fact_extractor.ledger import Ledger
    from fact_extractor.store import Layout

    drawn = await use(ctx_of(Ledger(Bid(Layout(root), "b1")), summaries()), "chart", kind="bar", title="Due dates", unit="days", points=[
        {"label": "Bids", "value": 3, "fact_ids": ["f_d1"]}, {"label": "Ghost", "value": 9, "fact_ids": ["f_nope"]}])
    app, _ = app_with(root)
    async with client(app) as c:
        got = await c.get(f"{BID}/chat/charts/{drawn['chart_id']}")
        assert got.status_code == 200
        view = ChartView.model_validate(got.json())
        assert (view.id, view.kind, view.title, view.unit) == (drawn["chart_id"], "bar", "Due dates", "days")
        assert [(p.label, p.value, p.fact_ids, p.disputed) for p in view.points] == [("Bids", 3.0, ["f_d1"], True)]  # f_d1 is in the bid's open conflict
        assert view.dropped == drawn["dropped"] and len(view.dropped) == 1
        assert (await c.get(f"{BID}/chat/charts/c_9999999999")).status_code == 404
        assert (await c.get(f"{BID}/chat/charts/..%2Fmanifest")).status_code == 404


# --- where the time went ---------------------------------------------------------------------------------------------


def logged_session(root):
    """A session of the bid holding the hand-made events of `chatkit.timed_session`; its id."""
    store = ChatStore(Bid(Layout(root), "b1"))
    sid = store.session()
    store.append_events(sid, timed_session(sid))
    return sid


async def test_the_timing_of_a_session_and_of_its_turns(root):
    app, _ = app_with(root)
    sid = logged_session(root)
    async with client(app) as c:
        r = (await c.get(f"{BID}/chat/timing", params={"session_id": sid})).json()
        assert (r["conversations"], r["turns"], r["seconds"], r["from_lookups"], r["drafts"], r["tick_only"]) == (1, 2, 17.7, 1, 0, 1)
        by = {g["group"]: g for g in r["groups"]}
        assert by["breakdown"]["label"] == "Splitting the question" and by["breakdown"]["about"]
        assert (by["breakdown"]["calls"], by["breakdown"]["seconds"], by["breakdown"]["usd"]) == (2, 6.2, 0.002)
        assert round(by["breakdown"]["share"], 3) == round(6.2 / 17.7, 3)
        assert r["refused"] == []
        first, second = r["per_turn"]
        assert (first["seconds"], first["first_words_at"], second["first_words_at"]) == (14.2, 12.0, 1.4)
        assert [g["group"] for g in first["groups"]][:3] == ["breakdown", "explore: lookups", "explore: propose"]
        assert first["steps"] == [{"seq": 2, "label": "Splitting the question"}, {"seq": 4, "label": "Looking things up, round 1"},
                                  {"seq": 5, "label": "Writing the plan, round 2"}, {"seq": 6, "label": "Only ticking steps off"},
                                  {"seq": 7, "label": "Writing the answer"}]


async def test_the_events_of_a_session_say_which_unanswered_calls_failed_and_which_were_replaced(root):
    app, _ = app_with(root)
    store = ChatStore(Bid(Layout(root), "b1"))
    sid = store.session()
    call = {"event": "llm_call", "session_id": sid, "turn_id": "t1", "purpose": "loop", "tool_calls": []}
    store.append_events(sid, [{**call, "seq": 1, "text_chars": 3, "cut": True}, {**call, "seq": 2, "text_chars": 0, "error": "TimeoutError: x"},
                              {**call, "seq": 3, "text_chars": 40, "model": "m"}, {"event": "tool", "session_id": sid, "turn_id": "t1", "seq": 4}])
    async with client(app) as c:
        events = (await c.get(f"{BID}/chat/sessions/{sid}")).json()["events"]
    assert [e.get("call_state") for e in events] == ["replaced", "failed", None, None]


async def test_the_timing_of_all_the_sessions_of_a_bid_is_combined(root):
    app, _ = app_with(root)
    async with client(app) as c:
        assert (await c.get(f"{BID}/chat/timing")).json()["turns"] == 0
        logged_session(root)
        (await c.delete(f"{BID}/chat")).raise_for_status()  # the next session is a new one
        logged_session(root)
        r = (await c.get(f"{BID}/chat/timing")).json()
        assert (r["conversations"], r["turns"], r["seconds"], r["per_turn"]) == (2, 4, 35.4, [])
        assert {g["group"]: g["calls"] for g in r["groups"]}["breakdown"] == 4
        assert (await c.get(f"{BID}/chat/timing", params={"session_id": "s_000000000000"})).status_code == 404


# --- the card of ask_customer and the click on it (DECISIONS 9.40) ----------------------------------------------------

ASKING = call("ask_customer", "a1", question="Which date do you mean?", kind="fact", options=["f_d1", "f_d2"])


async def asked(c):
    ev = await say(c, "Move the date to January 2.")
    return ev[-1]["message"]["ask"]


async def test_a_reply_that_asks_carries_the_card_in_the_stream_and_in_the_history(root):
    app, _ = app_with(root, [ASKING])
    async with client(app) as c:
        card = await asked(c)
        assert card["question"] == "Which date do you mean?" and card["kind"] == "fact" and card["ask_id"].startswith("a_")
        assert card["options"] == [{"id": "f_d1", "label": "Bids due March 3", "detail": "Schedule"},
                                   {"id": "f_d2", "label": "Bids due March 5", "detail": "Term"}]
        hist = (await c.get(f"{BID}/chat")).json()
        assert hist[-1]["ask"] == card and hist[0]["ask"] is None


async def test_a_click_that_answers_no_card_is_400(root):
    app, model = app_with(root, ["Done."])
    async with client(app) as c:
        r = await c.post(f"{BID}/chat", json={"message": "x", "choice": {"ask_id": "a_1", "option": "f_d1"}})
        assert r.status_code == 400
        assert r.json() == {"detail": "choice.ask_id: no question a_1 is waiting; the last reply asked nothing with choices"}
        assert (await c.get(f"{BID}/chat")).json() == [] and model.chat_calls == []  # nothing was said or asked


async def test_a_click_with_the_wrong_ask_id_or_an_option_the_card_lacks_is_400(root):
    app, model = app_with(root, [ASKING])
    async with client(app) as c:
        card = await asked(c)
        r = await c.post(f"{BID}/chat", json={"message": "x", "choice": {"ask_id": "a_nope", "option": "f_d1"}})
        assert r.status_code == 400 and r.json()["detail"] == f"choice.ask_id: no question a_nope is waiting; the question waiting is {card['ask_id']}"
        r = await c.post(f"{BID}/chat", json={"message": "x", "choice": {"ask_id": card["ask_id"], "option": "f_r1"}})
        assert r.status_code == 400 and r.json()["detail"] == (
            f"choice.option: f_r1 is not an option of question {card['ask_id']}; the options are: f_d1, f_d2")
        assert (await c.post(f"{BID}/chat", json={"message": "x", "choice": {"ask_id": card["ask_id"]}})).status_code == 400  # option is required
        assert (await c.post(f"{BID}/chat", json={"message": "x", "choice": {"ask_id": "a", "option": "b", "x": 1}})).status_code == 400
        assert len((await c.get(f"{BID}/chat")).json()) == 2 and len(model.chat_calls) == 1  # still the one question and its card


async def test_a_good_click_reaches_the_turn_and_the_model_is_told_what_was_picked(root):
    app, model = app_with(root, [ASKING], ["Thanks."])
    async with client(app) as c:
        card = await asked(c)
        ev = await c.post(f"{BID}/chat", json={"message": "Bids due March 5", "choice": {"ask_id": card["ask_id"], "option": "f_d2"}})
        assert ev.status_code == 200, ev.text
        assert events_of(ev.text)[-1]["message"]["text"] == "Thanks."
    sent = model.seen[1]
    assert sent[-1] == {"role": "system", "content": sent[-1]["content"]} and sent[-1]["content"].startswith(
        "The customer picked: f_d2 (Bids due March 5)\n")
    assert sent[-2] == {"role": "user", "content": "Bids due March 5"}


async def test_a_message_without_a_choice_is_still_handled_as_before(root):
    app, model = app_with(root, [ASKING], ["Thanks."])
    async with client(app) as c:
        await asked(c)
        await say(c, "The first one")
    assert not any("The customer picked" in str(m) for m in model.seen[1])


async def test_the_role_picked_under_acting_as_reaches_the_model_and_none_means_no_role(root):
    app, model = app_with(root, ["One."], ["Two."])
    async with client(app) as c:
        await c.post(f"{BID}/chat", json={"message": "mine?", "acting_as": "CFO"})
        await c.post(f"{BID}/chat", json={"message": "mine?"})
    assert [call[-2]["content"] for call in model.seen] == [acting_as_note("CFO"), NO_ROLE]
