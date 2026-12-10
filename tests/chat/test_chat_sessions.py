"""Chat sessions on disk: the current one, clearing, deleting, bad ids, the listing. No model is called."""

import json

import pytest
from chatkit import ScriptedChat, run_chat, summaries
from ledger_kit import make_ledger

from fact_extractor.chat import ChatStore
from fact_extractor.ledger import NotFound


@pytest.fixture
def ledger(tmp_path):
    return make_ledger(tmp_path)


@pytest.fixture
def svc():
    return summaries()


def kinds(events):
    return [e["event"] for e in events]


async def test_a_session_runs_until_the_chat_is_cleared(ledger, svc):
    store = ChatStore(ledger.bid)
    await run_chat(ledger, svc, ScriptedChat(["one"]))
    await run_chat(ledger, svc, ScriptedChat(["two"]))
    first = store.session()
    assert first.startswith("s_") and len(first) == 14
    assert {m["session_id"] for m in store.messages()} == {first}
    assert len({m["turn_id"] for m in store.messages()}) == 2  # one turn id per customer message, shared by its reply
    store.clear()
    await run_chat(ledger, svc, ScriptedChat(["three"]))
    second = store.session()
    assert second != first
    sessions = store.sessions()
    assert [s["session_id"] for s in sessions] == [second, first]  # newest first, the old log is kept
    assert [s["turns"] for s in sessions] == [1, 2] and [s["current"] for s in sessions] == [True, False]
    assert kinds(store.events(first)).count("user_message") == 2


async def test_each_session_is_a_file_with_its_session_line_first(ledger, svc):
    store = ChatStore(ledger.bid)
    await run_chat(ledger, svc, ScriptedChat(["one"]))
    first = store.session()
    folder = ledger.bid.paths.chat
    assert (folder / "current.json").is_file() and json.loads((folder / "current.json").read_text()) == {"session_id": first}
    lines = [json.loads(x) for x in (folder / f"{first}.jsonl").read_text().splitlines()]
    assert lines[0]["event"] == "session" and lines[0]["session_id"] == first and lines[0]["started"]
    assert "message" in kinds(lines)
    assert "session" not in kinds(store.events(first)) and "message" not in kinds(store.events(first))
    # the messages are the current conversation only; clearing keeps the old session's file as the log
    store.clear()
    assert store.messages() == [] and not (folder / "current.json").exists()
    assert (folder / f"{first}.jsonl").is_file() and kinds(store.events(first))[0] == "user_message"
    await run_chat(ledger, svc, ScriptedChat(["two"]))
    second = store.session()
    assert second != first and (folder / f"{second}.jsonl").is_file()
    assert [m["text"] for m in store.messages() if m["role"] == "assistant"] == ["two"]
    assert {m["session_id"] for m in store.messages()} == {second}


async def test_the_listing_counts_each_session_s_faults_by_kind(ledger, svc):
    store = ChatStore(ledger.bid)
    await run_chat(ledger, svc, ScriptedChat(["Fine."]), "When?")
    await run_chat(ledger, svc, ScriptedChat(["Fine."]), "You still did not say when")
    await run_chat(ledger, svc, ScriptedChat(["Fine."]), "Again, when is it due?")
    first = store.session()
    store.clear()
    await run_chat(ledger, svc, ScriptedChat(["Fine."]), "Anything?")
    second = store.session()
    assert {s["session_id"]: s["faults"] for s in store.sessions()} == {first: {"user_repeats": 2}, second: {}}


def test_bad_session_ids_are_not_found(ledger):
    store = ChatStore(ledger.bid)
    for sid in ("../../etc", "s_000000000000", "nope"):
        with pytest.raises(NotFound):
            store.events(sid)


async def test_deleting_sessions(ledger, svc):
    store = ChatStore(ledger.bid)
    await run_chat(ledger, svc, ScriptedChat(["one"]))
    old = store.session()
    store.clear()
    await run_chat(ledger, svc, ScriptedChat(["two"]))
    cur = store.session()
    # an old session: only its log goes; the chat stays
    assert store.delete(old) == {"ok": True, "deleted": [old], "chat_cleared": False}
    assert [s["session_id"] for s in store.sessions()] == [cur] and len(store.messages()) == 2
    with pytest.raises(NotFound):
        store.events(old)
    # the current session: the chat is cleared too, and the next message starts a new session
    assert store.delete(cur)["chat_cleared"] is True
    assert store.messages() == [] and store.sessions() == []
    await run_chat(ledger, svc, ScriptedChat(["three"]))
    assert store.session() not in (old, cur)
    with pytest.raises(NotFound):
        store.delete("../../facts")
    r = store.delete_all()
    assert r["chat_cleared"] and len(r["deleted"]) == 1 and store.sessions() == [] and store.messages() == []
    assert ledger.bid.paths.facts.exists() and store.delete_all()["deleted"] == []  # facts untouched; deleting none is fine
