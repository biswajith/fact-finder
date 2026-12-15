"""The question's parts: before the planner's first lookup, what the answer is made of, each part searched (DECISIONS 9.25).

The planner runs without reasoning (9.6) and turned the question's own words into searches. Asked the three-year contract
value, it searched "three year contract value" and never looked for the yearly figure the total is computed from, so it
missed "The target ARR is $168,000." on a test bid even with the search by meaning (9.31: it ranks 13th for the question, 1st
for "What is our target ARR for this opportunity?").

One call with reasoning and no tools (9.6 forbids only both together) writes the questions whose answers the bid would have
to give: the figure itself, each figure it is computed from, each thing that changes it, and where our own side records
one. It is shown the names of the values the bid records, so it asks for a figure by what the bid calls it. The question and
its parts then run as one search (by words and by meaning), added to the conversation as the planner's first lookup, with a
note that lists the parts. The planner still decides what answers the question, and may look up more.

New questions only: a reply to a plan is judged, and a plan written again is not broken down again. A failed call, or one
that gives no parts, leaves the planner to look things up as before.
"""

from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator

from ..domain.records import Rec, rec_list, text
from ..ledger.brief import brief
from ..llm import ChatMessage, ToolCall
from ..text.templates import fill, load
from .calls import CallPlan, assistant_calls, stream_logged, system_msg, tool_msg, user_msg
from .state import TurnState
from .toolrun import run_logged

MAX_PARTS = 6
MAX_VALUE_NAMES = 200
BREAKDOWN_EFFORT = "low"
CALL_ID = "breakdown"

BREAKDOWN_SYSTEM = load("fact_extractor.chat", "prompts/breakdown-system.md")

NOTE = load("fact_extractor.chat", "prompts/breakdown-note.md", slots=("parts",))

_BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s*")


def parts_of(raw: str, question: str) -> list[str]:
    """The parts the call wrote: one per line, bullets and numbers taken off, the question itself and repeats left out."""
    seen = {question.strip().lower()}
    out: list[str] = []
    for line in raw.splitlines():
        part = _BULLET.sub("", line).strip()
        if not part or len(part) > 200 or part.lower() in seen:
            continue
        seen.add(part.lower())
        out.append(part)
    return out[:MAX_PARTS]


def named_conflict(s: TurnState) -> Rec | None:
    """The brief of the conflict a conflict card's click or words are about (`Ctx.named_conflict`); None for any other message."""
    found = s.ctx.ledger.state().conflict(s.ctx.named_conflict) if s.ctx.named_conflict else None
    return brief(s.ctx.ledger, found) if found is not None else None


def conflict_block(b: Rec) -> str:
    """The conflict the question is about, as the call is shown it: its title and every source in full."""
    said = [f"- {text(x, 'doc_label')}: {' '.join(text(x, 'text').split())}" for x in rec_list(b.get("sources")) if text(x, "text")]
    return "\n".join([f"The question is about this conflict: {text(b, 'title')}", *(["What its sources say:", *said] if said else [])])


def asked_with(s: TurnState, conflict: Rec | None = None) -> str:
    """What the call is shown: the bid's value names, the customer's earlier questions in this conversation (or, for a message
    about a conflict, the conflict in their place: earlier questions are about something else), the question."""
    names = ", ".join(sorted({text(v, "key") for v in s.ctx.ledger.state().values if text(v, "key")})[:MAX_VALUE_NAMES])
    earlier = [m["content"] for m in s.history if m["role"] == "user"][-3:] if conflict is None else []
    return "\n\n".join(x for x in (
        f"Values the bid records: {names}" if names else "",
        "Earlier questions in this conversation:\n" + "\n".join(f"- {q}" for q in earlier) if earlier else "",
        conflict_block(conflict) if conflict is not None else "",
        f"The question: {s.user_text}") if x)


async def break_down(s: TurnState, ask: list[ChatMessage]) -> AsyncIterator[Rec]:
    """Write the question's parts, search them with the question, and add that search to `ask` as the first lookup. Yields
    the search's event; yields nothing when the call fails or gives no parts."""
    conflict = named_conflict(s)
    messages = [system_msg(BREAKDOWN_SYSTEM), user_msg(asked_with(s, conflict))]
    try:
        raw = "".join([i async for i in stream_logged(s.agent.model, messages, [], tlog=s.tlog,
                                                       plan=CallPlan("breakdown", None, effort=BREAKDOWN_EFFORT, extra={"effort": BREAKDOWN_EFFORT}))
                       if isinstance(i, str)])
    except Exception:  # logged by stream_logged; the planner looks things up as before
        return
    parts = parts_of(raw, s.user_text)
    s.tlog.log("breakdown", parts=[*parts])
    if not parts:
        return
    asked = [text(conflict, "title")] if conflict is not None else []  # the customer's words alone ("explain this") name nothing to find
    call = ToolCall(CALL_ID, "search", json.dumps({"queries": [*asked, s.user_text, *parts]}, ensure_ascii=False))
    run = await run_logged(s, call, 0)
    label = f"Looked up {len(parts)} parts of the question"
    s.steps[-1]["label"] = label
    ask += [assistant_calls("", [call]), tool_msg(call.id, run.result), system_msg(fill(NOTE, parts="; ".join(parts)))]
    yield {**run.event, "label": label}
