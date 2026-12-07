"""The chat of a bid: the conversation, its session logs, and one message (a stream of events)."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import Response, StreamingResponse

from ..chat import Agent, ChatStore, chat
from ..chat import timing
from ..chat.ask import Choice, OutlineChoice, find_choice
from ..chat.calendars import stored_calendar
from ..chat.charts import stored_chart
from ..chat.tools_outline import clicked, replaced_by
from ..chat.ics import ics_name, to_ics
from ..domain.records import Rec, items, number, recs, sub, text
from .deps import BidDep, Config, LedgerDep, Svc
from ..ledger import BadRequest, NotFound
from ..store.layout import BidPaths
from ..outline import answerable
from ..outline.stored import stored_outline
from ..summaries.table import stored_table
from ..summaries.writeup import stored_writeup
from .wire import (CalendarView, ChartView, ChatIn, ChatMessageView, ChatTiming, Ok, OutlineOut, SessionDetail, SessionsDeleted, TurnTiming, WriteupView, WrittenTableView, blob)

router = APIRouter()


def sse(event: Rec) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@router.get("/api/bids/{bid}/chat")
async def get_chat(bid: BidDep) -> list[ChatMessageView]:
    return [ChatMessageView.model_validate(m) for m in ChatStore(bid).messages()]


@router.delete("/api/bids/{bid}/chat")
async def clear_chat(bid: BidDep) -> Ok:
    ChatStore(bid).clear()
    return Ok()


@router.get("/api/bids/{bid}/chat/sessions")
async def list_sessions(bid: BidDep) -> list[dict[str, object]]:
    """Every chat session of the bid, newest first, with its totals."""
    return [blob(s) for s in ChatStore(bid).sessions()]


@router.get("/api/bids/{bid}/chat/sessions/{session_id}")
async def get_session(bid: BidDep, session_id: str) -> SessionDetail:
    """One session's metadata and its full event log."""
    store = ChatStore(bid)
    events = store.events(session_id)  # not found when there is no such session
    meta = next((s for s in store.sessions() if s["session_id"] == session_id), None)
    return SessionDetail(session=blob(meta) if meta is not None else None, events=[blob(e) for e in events])


def _timing(t: timing.Timing, per_turn: list[TurnTiming]) -> ChatTiming:
    return ChatTiming.model_validate({
        "conversations": t.conversations, "turns": t.turns, "seconds": round(timing.total_seconds(t), 3),
        "usd": round(sum(s.usd for s in t.spend.values()), 8), "groups": timing.group_rows(t), "from_lookups": t.from_lookups,
        "drafts": t.drafts, "tick_only": t.tick_only, "refused": timing.refused_rows(t), "per_turn": per_turn})


def _turn_timing(events: list[Rec], turn_id: str) -> TurnTiming:
    t = timing.of_turn(events, turn_id)
    return TurnTiming.model_validate({
        "turn_id": turn_id, "seconds": round(timing.total_seconds(t), 3), "first_words_at": timing.first_words_at(events, turn_id),
        "groups": timing.group_rows(t),
        "steps": [{"seq": e["seq"], "label": timing.step_label(e)} for e in events
                  if text(e, "turn_id") == turn_id and e.get("event") == "llm_call" and isinstance(e.get("seq"), int)]})


@router.get("/api/bids/{bid}/chat/timing")
async def chat_timing(bid: BidDep, session_id: str | None = None) -> ChatTiming:
    """Where the chat's time and dollars went, by stage: every session of the bid combined, or with `session_id` that one
    session, with the same for each of its turns."""
    store = ChatStore(bid)
    if session_id is not None:
        events = store.events(session_id)  # not found when there is no such session
        turn_ids = list(dict.fromkeys(text(e, "turn_id") for e in events if text(e, "turn_id")))
        return _timing(timing.of_events(events), [_turn_timing(events, turn) for turn in turn_ids])
    return _timing(timing.combine(timing.of_events(store.events(str(s["session_id"]))) for s in store.sessions()), [])


@router.delete("/api/bids/{bid}/chat/sessions/{session_id}")
async def delete_session(bid: BidDep, session_id: str) -> SessionsDeleted:
    """Delete one session's log; deleting the current session also clears the chat."""
    return SessionsDeleted.model_validate(ChatStore(bid).delete(session_id))


@router.delete("/api/bids/{bid}/chat/sessions")
async def delete_sessions(bid: BidDep) -> SessionsDeleted:
    return SessionsDeleted.model_validate(ChatStore(bid).delete_all())


async def _events(agent: Agent, message: str, choice: Choice | OutlineChoice | None) -> AsyncIterator[str]:
    async for ev in chat(agent, message, choice):
        yield sse(ev)


@router.get("/api/bids/{bid}/chat/writeups/{writeup_id}")
async def writeup(bid: BidDep, *, writeup_id: str) -> WriteupView:
    """A summary the chat wrote, as it was checked and stored: what a `[[summary:ID]]` line of an answer shows."""
    found = stored_writeup(bid.paths, writeup_id)
    if found is None:
        raise NotFound(f"no summary {writeup_id}")
    return WriteupView.model_validate({k: v for k, v in found.items() if k != "prompt"})  # which wording: not in the API


@router.get("/api/bids/{bid}/chat/tables/{table_id}")
async def table(bid: BidDep, *, table_id: str) -> WrittenTableView:
    """A table written for an Overview widget, as it was checked and stored."""
    found = stored_table(bid.paths, table_id)
    if found is None:
        raise NotFound(f"no table {table_id}")
    return WrittenTableView.model_validate({k: v for k, v in found.items() if k != "prompt"})  # which wording: not in the API


@router.get("/api/bids/{bid}/chat/charts/{chart_id}")
async def chart(bid: BidDep, *, chart_id: str) -> ChartView:
    """A chart the chat drew, as it was checked and stored: what a `[[chart:ID]]` line of an answer shows."""
    found = stored_chart(bid.paths, chart_id)
    if found is None:
        raise NotFound(f"no chart {chart_id}")
    return ChartView.model_validate(found)


@router.get("/api/bids/{bid}/chat/calendars/{calendar_id}")
async def calendar(bid: BidDep, *, calendar_id: str) -> CalendarView:
    """A calendar the chat made, as it was checked and stored: what a `[[calendar:ID]]` line of an answer shows."""
    found = stored_calendar(bid.paths, calendar_id)
    if found is None:
        raise NotFound(f"no calendar {calendar_id}")
    return CalendarView.model_validate(found)


@router.get("/api/bids/{bid}/chat/calendars/{calendar_id}/file")
async def calendar_file(bid: BidDep, *, calendar_id: str) -> Response:
    """The calendar as an .ics file, to import into Outlook, Google Calendar or Apple Calendar."""
    found = stored_calendar(bid.paths, calendar_id)
    if found is None:
        raise NotFound(f"no calendar {calendar_id}")
    return Response(to_ics(found), media_type="text/calendar; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{ics_name(found)}"'})


def _outline_out(paths: BidPaths, found: Rec) -> OutlineOut:
    """The stored outline as the page shows it: the parts with their counts, the questions, and the sums of its totals."""
    totals = [sub(sub(found, "totals"), k) for k in sub(found, "totals")]
    repair = sub(found, "repair")
    return OutlineOut.model_validate({
        "id": text(found, "id"), "about": text(found, "about"), "created": text(found, "created"),
        "parts": [{"key": text(p, "key"), "title": text(p, "title"), "kind": text(p, "kind"), "proposed": p.get("proposed") is True,
                   "returned_as": [str(r) for r in items(p, "returned_as")], "items": len(items(p, "items"))}
                  for p in recs(found, "parts")],
        "questions": [{"finding": text(q, "finding"), "question": text(q, "question"),
                       "options": [{"key": text(o, "key"), "label": text(o, "label")} for o in recs(q, "options")]}
                      for q in recs(found, "questions")],
        "answers": [{"question": text(a, "question"), "answer": text(a, "answer")} for a in recs(found, "answers")],
        "answerable": not replaced_by(paths, found) and not answerable(found),
        "counts": {"items": sum(number(t, "total") for t in totals), "left_out": sum(number(t, "left_out") for t in totals),
                   "sending": sum(number(t, "sending") for t in totals), "not_placed": sum(number(t, "not_placed") for t in totals)},
        "changes": len(items(repair, "changes")), "faults": len(items(found, "faults"))})


@router.get("/api/bids/{bid}/chat/outlines/{outline_id}")
async def outline(bid: BidDep, *, outline_id: str) -> OutlineOut:
    """A response outline the chat built, as stored: what an `[[outline:ID]]` line of an answer shows."""
    found = stored_outline(bid.paths, outline_id)
    if found is None:
        raise NotFound(f"no outline {outline_id}")
    return _outline_out(bid.paths, found)


@router.get("/api/bids/{bid}/chat/outlines/{outline_id}/outline.md")
async def outline_file(bid: BidDep, *, outline_id: str) -> Response:
    """The outline as a Markdown file to download."""
    found = stored_outline(bid.paths, outline_id)
    if found is None:
        raise NotFound(f"no outline {outline_id}")
    return Response(text(found, "markdown"), media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="outline.md"'})


def _checked_click(paths: BidPaths, store: ChatStore, body: ChatIn) -> Choice | OutlineChoice | None:
    """The button the message clicks, when it does: it must answer the card the last reply ends with, or an open question of the bid's
    latest outline that can be answered with that option. BadRequest otherwise, and when both kinds of click are given."""
    if body.choice is not None and body.outline_choice is not None:
        raise BadRequest("send choice or outline_choice, not both")
    if body.choice is not None:
        choice = Choice(body.choice.ask_id, body.choice.option)
        find_choice(store.messages(), choice)
        return choice
    if body.outline_choice is None:
        return None
    click = OutlineChoice(body.outline_choice.outline_id, body.outline_choice.finding, body.outline_choice.option)
    clicked(paths, click)
    return click


@router.post("/api/bids/{bid}/chat")
async def post_chat(bid: BidDep, ledger: LedgerDep, svc: Svc, *, settings: Config, body: ChatIn) -> StreamingResponse:
    """One customer message. The reply is a `text/event-stream` of the events of the turn (text, tool, progress, plan,
    changed, conflict, error, done). `choice` is a click on a button of the card the last reply ended with (its `ask`); `outline_choice` is a click on
    an option of an open question of the bid's latest outline; a click on anything else is refused with 400, and so are both together."""
    message = body.message.strip()
    if not message:
        raise BadRequest("message must not be empty")
    choice = _checked_click(bid.paths, ChatStore(bid), body)
    agent = Agent(ledger, svc.summaries, svc.chat, svc.planning, svc.checker, settings, vectors=svc.vectors)
    return StreamingResponse(_events(agent, message, choice), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
