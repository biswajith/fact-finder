"""What a winning fact points to: when the planner's lookups return a replaced fact, one call works out what the fact that
replaced it means for the answer, and those lookups run before the planner goes on (DECISIONS 9.28).

The planner runs without reasoning (9.6). Told in its prompt to read the winning fact and look up what it points to, it read
the fact and planned at once (4 of 5 runs on a test bid): the rule "contacting other employees may disqualify you" never led it
to ask who the one allowed contact is. Like the breakdown (9.32), one call with reasoning and no tools writes the questions,
which run as one search added to the planner's conversation with a note; the planner still decides what answers the question.

It runs once a turn: after the breakdown's search when that names a replaced fact with a winner (the planner may plan without
a lookup of its own), else after the first lookup round whose results do, while rounds remain. A
failed call, or one that gives no questions, leaves the planner as it was.
"""

from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator, Sequence

from ..domain.ids import FACT_ID
from ..domain.records import Rec, rec_list, strs, text
from ..domain.types import Json
from ..llm import ChatMessage, ToolCall
from ..text.templates import fill, load
from .breakdown import BREAKDOWN_EFFORT, parts_of
from .calls import CallPlan, assistant_calls, stream_logged, system_msg, tool_msg, user_msg
from .state import TurnState
from .toolrun import run_logged

MAX_PAIRS = 3
MAX_QUESTIONS = 4
CALL_ID = "winners"
_FACT_ID = re.compile(rf"\b{FACT_ID}\b")

WINNERS_SYSTEM = load("fact_extractor.chat", "prompts/winners-system.md")

SAME_SECTION = "same_section"  # the key get_fact puts a fact's section neighbours under
NOTE = load("fact_extractor.chat", "prompts/winners-note.md", slots=("pairs", "questions"))


def _read_only(result: Json) -> Json:
    """A tool result (a record, or its JSON as the model was sent it) without get_fact's `same_section`: those facts were
    shown, not read, so a replaced one among them is not followed."""
    data: Json = result
    if isinstance(result, str) and SAME_SECTION in result:
        try:
            data = json.loads(result)
        except ValueError:
            return result
    if isinstance(data, dict) and SAME_SECTION in data:
        return {k: v for k, v in data.items() if k != SAME_SECTION}
    return data


def pairs_in(s: TurnState, results: Sequence[Json], seen: set[str]) -> list[tuple[Rec, Rec]]:
    """The replaced facts the results name that have a winner, each with that winner, in the order first named; facts in
    `seen` are left out, and the ones returned are added to it."""
    state = s.ctx.ledger.state()
    out: list[tuple[Rec, Rec]] = []
    named = _FACT_ID.findall(json.dumps([_read_only(r) for r in results], ensure_ascii=False))
    for fid in dict.fromkeys(named):
        f = state.get(fid)
        if fid in seen or f is None or "replaced" not in strs(f, "flags") or not text(f, "replaced_by"):
            continue
        won = state.get(text(f, "replaced_by"))
        if won is None or won.get("deleted"):
            continue
        seen.add(fid)
        out.append((f, won))
    return out[:MAX_PAIRS]


def asked_with(question: str, pairs: list[tuple[Rec, Rec]]) -> str:
    lines = [f"The question: {question}", ""]
    for f, won in pairs:
        lines += [f"Replaced: {text(f, 'text')} [{text(f, 'fact_id')}]", f"Won: {text(won, 'text')} [{text(won, 'fact_id')}]", ""]
    return "\n".join(lines).rstrip()


async def follow(s: TurnState, ask: list[ChatMessage], pairs: list[tuple[Rec, Rec]]) -> AsyncIterator[Rec]:
    """Write what the winners point to, search it, and add that search to `ask`. Yields the search's event; yields nothing
    when the call fails or gives no questions."""
    messages = [system_msg(WINNERS_SYSTEM), user_msg(asked_with(s.user_text, pairs))]
    try:
        raw = "".join([i async for i in stream_logged(s.agent.model, messages, [], tlog=s.tlog,
                                                       plan=CallPlan(CALL_ID, None, effort=BREAKDOWN_EFFORT, extra={"effort": BREAKDOWN_EFFORT}))
                       if isinstance(i, str)])
    except Exception:  # logged by stream_logged; the planner goes on as before
        return
    questions = parts_of(raw, s.user_text)[:MAX_QUESTIONS]
    s.tlog.log("winners", pairs=[[text(f, "fact_id"), text(w, "fact_id")] for f, w in pairs], questions=[*questions])
    if not questions:
        return
    call = ToolCall(CALL_ID, "search", json.dumps({"queries": questions}, ensure_ascii=False))
    run = await run_logged(s, call, 0)
    found: list[Json] = [text(h, "fact_id") for r in rec_list(run.result.get("results")) for h in rec_list(r.get("hits")) if text(h, "fact_id")]
    s.tlog.log("winners_found", fact_ids=found)  # which facts the search showed the planner (tool results are not logged)
    label = "Looked up what replaced facts point to"
    s.steps[-1]["label"] = label
    said = "; ".join(f"[{text(f, 'fact_id')}] was replaced by [{text(w, 'fact_id')}]" for f, w in pairs)
    ask += [assistant_calls("", [call]), tool_msg(call.id, run.result),
            system_msg(fill(NOTE, pairs=said, questions="; ".join(questions)))]
    yield {**run.event, "label": label}
