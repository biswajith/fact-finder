"""A long chat tool says what it is doing: its progress lines are streamed before its own event. No model is called."""

import asyncio

import pytest
from chatkit import ScriptedChat, call, run_chat, summaries, types
from ledger_kit import make_ledger

from fact_extractor.chat.args import Args
from fact_extractor.chat.errors import ToolError
from fact_extractor.chat.tools import BY_NAME, tool


class NoArgs(Args):
    pass


def install(monkeypatch, name, handler):
    monkeypatch.setitem(BY_NAME, name, tool(name, NoArgs, handler, description="made up", label="Did it"))


async def talkative(ctx, _args):
    assert ctx.progress is not None
    ctx.progress("Reading the lists")
    await asyncio.sleep(0)
    ctx.progress("Checking the count")
    return {"ok": True}


async def test_a_tool_that_says_two_things_gives_two_progress_events_before_its_own(tmp_path, monkeypatch):
    install(monkeypatch, "talk", talkative)
    ws = make_ledger(tmp_path)
    events = await run_chat(ws, summaries(), ScriptedChat([call("talk")], ["Done."]))
    assert types(events) == ["progress", "progress", "tool", "text", "done"]
    assert events[0] == {"type": "progress", "name": "talk", "text": "Reading the lists"}
    assert events[1]["text"] == "Checking the count"
    assert events[2]["ok"] is True


async def test_a_tool_that_fails_after_saying_something_still_gives_what_it_said(tmp_path, monkeypatch):
    async def failing(ctx, _args):
        ctx.progress("Starting")
        raise ToolError("no outline could be built")

    install(monkeypatch, "talk", failing)
    ws = make_ledger(tmp_path)
    events = await run_chat(ws, summaries(), ScriptedChat([call("talk")], ["Sorry."]))
    assert types(events)[:2] == ["progress", "tool"]
    assert events[0]["text"] == "Starting" and events[1]["ok"] is False and "no outline could be built" in events[1]["label"]


async def test_progress_is_set_only_while_a_tool_runs_and_a_quiet_tool_gives_its_usual_events(tmp_path, monkeypatch):
    seen = []

    async def quiet(ctx, _args):
        seen.append(ctx.progress is not None)
        return {}

    install(monkeypatch, "quiet", quiet)
    ws = make_ledger(tmp_path)
    events = await run_chat(ws, summaries(), ScriptedChat([call("quiet")], ["Done."]))
    assert types(events) == ["tool", "text", "done"] and seen == [True]


async def test_a_cancelled_turn_leaves_no_task_running(tmp_path, monkeypatch):
    from chatkit import NO_COMPOSE

    from fact_extractor.chat import Agent, chat

    started = asyncio.Event()
    cancelled = []

    async def slow(ctx, _args):
        ctx.progress("Working")
        started.set()
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            cancelled.append(True)
            raise
        return {}

    install(monkeypatch, "slow", slow)
    ws = make_ledger(tmp_path)

    async def consume():
        agent = Agent(ws, summaries(), ScriptedChat([call("slow")], ["Done."]), None, None, NO_COMPOSE)
        return [e async for e in chat(agent, "hello")]

    turn = asyncio.ensure_future(consume())
    await asyncio.wait_for(started.wait(), 5)
    turn.cancel()
    with pytest.raises(asyncio.CancelledError):
        await turn
    assert cancelled == [True]
    assert [t for t in asyncio.all_tasks() if t is not asyncio.current_task()] == []


async def test_what_a_tool_shows_as_it_builds_streams_between_its_lines_in_the_order_told(tmp_path, monkeypatch):
    seen = []

    async def building(ctx, _args):
        ctx.progress("Placing")
        ctx.build({"kind": "items", "items": []})
        await asyncio.sleep(0)
        ctx.progress("Placed")
        seen.append(ctx)
        return {"ok": True}

    install(monkeypatch, "build", building)
    ws = make_ledger(tmp_path)
    events = await run_chat(ws, summaries(), ScriptedChat([call("build")], ["Done."]))
    assert types(events) == ["progress", "outline_build", "progress", "tool", "text", "done"]
    assert events[1] == {"type": "outline_build", "name": "build", "event": {"kind": "items", "items": []}}
    assert seen[0].build is None and seen[0].progress is None  # set only while the tool runs
