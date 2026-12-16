"""The chat of a bid: the conversation, its session logs, and one message (a stream of events)."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import Response, StreamingResponse

from ..chat import Agent, ChatStore, chat
from ..chat import timing
from ..chat.ask import Choice, ConflictChoice, ConflictTalk, OutlineChoice, conflict_clash, conflict_talk, find_choice
from ..chat.calendars import stored_calendar
from ..chat.charts import stored_chart
from ..chat.faults import call_states
from ..chat.tools_outline import clicked
from ..chat.ics import ics_name, to_ics
from ..domain.records import Rec, number, text
from .deps import BidDep, Config, LedgerDep, Svc, being_read
from ..ledger import BadRequest, Ledger, NotFound
from ..summaries.table import csv_name, stored_table, table_csv
from ..summaries.writeup import stored_writeup
from .wire import (CalendarView, ChartView, ChatIn, ChatMessageView, ChatTiming, Ok, SessionDetail, SessionRowView, SessionsDeleted, TurnTiming, WriteupView, WrittenTableView, blob)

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
async def list_sessions(bid: BidDep) -> list[SessionRowView]:
    """Every chat session of the bid, newest first, with its totals."""
    return [SessionRowView.model_validate(s) for s in ChatStore(bid).sessions()]


@router.get("/api/bids/{bid}/chat/sessions/{session_id}")
async def get_session(bid: BidDep, session_id: str) -> SessionDetail:
    """One session's metadata and its full event log."""
    store = ChatStore(bid)
    events = store.events(session_id)  # not found when there is no such session
    meta = next((s for s in store.sessions() if s["session_id"] == session_id), None)
    states = call_states(events)  # a model call no model answered: "failed", or "replaced" (a draft a later call replaced; chat/faults.py)
    shown = [{**blob(e), "call_state": states[number(e, "seq")]} if e.get("event") == "llm_call" and number(e, "seq") in states else blob(e) for e in events]
    return SessionDetail(session=blob(meta) if meta is not None else None, events=shown)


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


async def _events(agent: Agent, message: str, choice: Choice | OutlineChoice | ConflictChoice | ConflictTalk | None, *, acting_as: str) -> AsyncIterator[str]:
    async for ev in chat(agent, message, choice, acting_as=acting_as):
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


@router.get("/api/bids/{bid}/chat/tables/{table_id}/file")
async def table_file(bid: BidDep, *, table_id: str) -> Response:
    """The table as a CSV file (columns and a Sources column of fact IDs), to open in a spreadsheet."""
    found = stored_table(bid.paths, table_id)
    if found is None:
        raise NotFound(f"no table {table_id}")
    return Response(table_csv(found).encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{csv_name(found)}"'})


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


def _checked_click(ledger: Ledger, store: ChatStore, body: ChatIn) -> Choice | OutlineChoice | ConflictChoice | ConflictTalk | None:
    """The button the message clicks, when it does: it must answer the card the last reply ends with, an open question of the bid's
    latest outline that can be answered with that option, or be picks of an open conflict that clash. BadRequest otherwise, and when
    more than one kind of click is given."""
    given = [n for n, c in (("choice", body.choice), ("outline_choice", body.outline_choice), ("conflict_choice", body.conflict_choice),
                                  ("conflict_talk", body.conflict_talk))
             if c is not None]
    if len(given) > 1:
        raise BadRequest(f"send {' or '.join(given)}, not both" if len(given) == 2 else "send only one of choice, outline_choice, conflict_choice and conflict_talk")
    if body.choice is not None:
        choice = Choice(body.choice.ask_id, body.choice.option)
        find_choice(store.messages(), choice)
        return choice
    if body.conflict_choice is not None:
        pick = ConflictChoice(body.conflict_choice.conflict_id, tuple(body.conflict_choice.options), body.conflict_choice.text)
        conflict_clash(ledger.state(), pick)
        return pick
    if body.conflict_talk is not None:
        talk = ConflictTalk(body.conflict_talk.conflict_id, body.conflict_talk.suggestion)
        conflict_talk(ledger, talk)
        return talk
    if body.outline_choice is None:
        return None
    click = OutlineChoice(body.outline_choice.outline_id, body.outline_choice.finding, body.outline_choice.option)
    clicked(ledger.bid.paths, click)
    return click


@router.post("/api/bids/{bid}/chat")
async def post_chat(bid: BidDep, ledger: LedgerDep, svc: Svc, *, settings: Config, body: ChatIn) -> StreamingResponse:
    """One customer message. The reply is a `text/event-stream` of the events of the turn (text, tool, progress, outline_build,
    plan, changed, conflict, error, done). `choice` is a click on a button of the card the last reply ended with (its `ask`); `outline_choice` is a click on
    an option of an open question of the bid's latest outline; `conflict_choice` hands over picks of an open conflict that clash (the conflict, the
    option indexes, own words if any) to talk through: nothing is recorded; `conflict_talk` (the conflict, the index of the suggested answer clicked or none) talks about an open conflict: the message is what the customer said and the model gets the conflict in full. A click on anything else is refused with 400, and so are two kinds together."""
    message = body.message.strip()
    if not message:
        raise BadRequest("message must not be empty")
    choice = _checked_click(ledger, ChatStore(bid), body)
    agent = Agent(ledger, svc.holder, svc.chat, svc.planning, svc.checker, settings, vectors=svc.vectors,
                  cards=svc.cards, reading=being_read(svc, bid), small=svc.models.small)
    return StreamingResponse(_events(agent, message, choice, acting_as=body.acting_as), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
