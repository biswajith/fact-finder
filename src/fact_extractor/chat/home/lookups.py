"""Looking in each bid of the context, one after the other, with the lookups of the bid chat's planning (`explore.explore`):
the same read tools and the same breakdown of the question, over that bid's own ledger. Writes are refused there by
`guards.check_phase` while the turn is exploring, so nothing is changed whatever the model calls.

What a lookup keeps is what was found: the results of the tools it ran and the findings of the plan it ended with. Its plan
is never shown, asked for or run."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field

from ...domain.records import Rec
from ...llm import ChatMessage
from ...matrix import MatrixService
from ...text.templates import load
from ..agent import Agent
from ..calls import system_msg, user_msg
from ..actingas import acting_as_note
from ..contents import contents_text, maps_of, places_of, purposes_of
from ..bidrecord import BidRecord, bid_record
from ..ctx import Ctx
from ..explore import explore
from ..history import cache_key
from ..prompt import state_message, system_prompt
from ..search import documents_of
from ..state import TurnState
from ..turn import as_messages
from .outputs import Made, made_in, made_text
from .state import HomeTurn

BID_NOTE = load("fact_extractor.chat", "prompts/home-bid-note.md")
PLAN_TOOLS = ("propose_plan", "update_plan")


@dataclass
class Found:
    """What the lookups in one bid found."""

    bid_id: str
    name: str
    results: list[tuple[str, str]] = field(default_factory=list)  # (tool name, the result as the model was shown it)
    findings: str = ""
    record: str = ""  # the bid's own record, compact (`record_text`); empty until the lookups start
    made: list[Made] = field(default_factory=list)  # the outputs the lookups stored in the bid (`outputs.made_in`)


def _state(t: HomeTurn, bid_id: str) -> TurnState:
    agent, text, tlog = t.agent, t.text, t.tlog
    ledger = agent.ledger_of(bid_id)
    holder = agent.holder_of(bid_id)
    inner = Agent(ledger, holder, agent.model, None, agent.checker, agent.settings, agent.vectors)
    ctx = Ctx(ledger, holder, checker=agent.checker, tlog=tlog, said=text, log_start=len(ledger.log()), vectors=agent.vectors,
              exploring=True)
    maps = maps_of(ledger)
    ctx.places = places_of(maps)
    contents = contents_text(maps, documents_of(ledger), purposes_of(ledger, maps))
    ask: list[ChatMessage] = [system_msg(system_prompt(skills=False)), *([system_msg(contents)] if contents else []), *as_messages(t.history),
                              system_msg(state_message(ledger.state())), system_msg(BID_NOTE),
                              system_msg(acting_as_note(t.acting_as)), user_msg(text)]
    return TurnState(inner, agent.store, tlog, ctx, text, t.history, "", cache_key(ledger.bid.folder), {}, ask, None)


def _results(ask: Sequence[ChatMessage], start: int) -> list[tuple[str, str]]:
    """The tool results added to the conversation from `start` on, each with the name of the tool that gave it."""
    names: dict[str, str] = {}
    out: list[tuple[str, str]] = []
    for m in ask[start:]:
        plain = dict(m)
        calls = plain.get("tool_calls")
        for c in calls if isinstance(calls, list) else []:
            if isinstance(c, dict) and isinstance(c.get("function"), dict):
                names[str(c["id"])] = str(c["function"]["name"])
        content = plain.get("content")
        if plain.get("role") == "tool" and isinstance(content, str):
            name = names.get(str(plain.get("tool_call_id")), "lookup")
            if name not in PLAN_TOOLS:
                out.append((name, content))
    return out


def _shown(event: Rec, found: Found) -> Rec:
    """A tool event of the lookups as the page shows it: which bid it was in, and the bid's name before the label."""
    return {**event, "bid": found.bid_id, "label": f"{found.name}: {event.get('label', '')}"}


async def look_in(t: HomeTurn, found: Found) -> AsyncIterator[Rec]:
    """Look in one bid for what `text` needs; fill `found`. Yields a progress line, then the tool events (with `bid`)."""
    yield {"type": "progress", "name": "lookup", "text": f"Looking in {found.name}"}
    t.tlog.log("home_bid", bid=found.bid_id)
    holder = t.agent.holder_of(found.bid_id)
    found.record = record_text(bid_record(t.agent.ledger_of(found.bid_id), MatrixService(holder.model),
                                          reading=t.agent.reading(found.bid_id)))
    s = _state(t, found.bid_id)
    start = len(s.messages)
    try:
        async for event in explore(s, s.messages, new_question=True):
            if event.get("type") == "tool":
                yield _shown(event, found)
    finally:
        found.results = _results(s.messages, start)
        found.made = made_in(t.agent.ledger_of(found.bid_id).bid.paths, found.results)
        proposed = s.ctx.proposed
        found.findings = proposed.findings if proposed is not None and proposed.findings else ""


def record_text(record: BidRecord) -> str:
    """The record as compact JSON for the combining call. Left out because they only add length: the ID and name (the block's
    heading has them), each document's uploaded file name and page count, and an empty error or an issue it does not have."""
    docs = [{k: v for k, v in {"no": d["no"], "label": d["label"], "type": d["type"], "issue_number": d["issue_number"],
                               "issue_date": d["issue_date"], "status": d["status"], "error": d["error"], "facts": d["facts"]}.items()
             if v not in (None, "")} for d in record["documents"]]
    kept = {k: v for k, v in record.items() if k not in ("id", "name", "documents")}
    return json.dumps({**kept, "documents": docs}, ensure_ascii=False, separators=(",", ":"))


def render(found: Found, budget: int) -> str:
    """The block of one bid for the combining call: its RECORD (up to a third of `budget`), its findings (up to a third of what
    is left), then each result, and MADE (the outputs the lookups stored, never cut), the whole within about `budget` characters.
    Each result gets an equal share of what is left, cut where it is longer."""
    record = _clipped(found.record, budget // 3) if found.record else ""
    made = made_text(found.bid_id, found.made)
    left = budget - len(record) - len(made)
    findings = found.findings[: left // 3]
    left -= len(findings)
    parts = [f"RECORD\n{record}"] if record else []
    parts += [f"FINDINGS\n{findings}"] if findings else []
    for n, (name, result) in enumerate(found.results):
        share = max(200, left // (len(found.results) - n))
        shown = _clipped(result, share)
        left -= len(shown)
        parts.append(f"{name} result\n{shown}")
    parts += [made] if made else []
    return "\n\n".join(parts) or "(the lookups found nothing)"


def _clipped(result: str, n: int) -> str:
    try:
        compact = json.dumps(json.loads(result), ensure_ascii=False, separators=(",", ":"))
    except ValueError:
        compact = result
    return compact if len(compact) <= n else compact[: n - 1] + "…"
