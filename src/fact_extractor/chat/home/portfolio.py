"""The answer with no bid in context: a short loop of model rounds whose one tool, `list_bids`, reads what is known of every bid
(`bidtool.py`), then an answer written with the tool switched off."""

from __future__ import annotations

from collections.abc import AsyncIterator

from ...domain.records import Rec, recs, strs
from ...llm import ChatMessage, ToolCall, ToolSpec
from ...text.templates import load
from ..actingas import acting_as_note
from ..calls import CallPlan, assistant_calls, parsed_args, stream_logged, system_msg, tool_msg, user_msg
from ..turn import as_messages
from ..tools import parse_arguments
from ..errors import ToolError
from .bidtool import LIST_BIDS_SPEC, list_bids
from .combine import HOME_SYSTEM
from .ruletool import COMPANY_RULES_SPEC, get_company_rules
from .state import HomeTurn

HOME_TOOL_SPECS: list[ToolSpec] = [LIST_BIDS_SPEC, COMPANY_RULES_SPEC]

ROUNDS = 4  # rounds with the tool; one more call, with it switched off, writes the answer
PORTFOLIO = load("fact_extractor.chat", "prompts/home-portfolio.md")


def fact_ids_by_bid(result: Rec) -> dict[str, set[str]]:
    """The fact IDs a `list_bids` result shows, by bid: the ones the answer may cite (a keyed value's and the due date's)."""
    out: dict[str, set[str]] = {}
    for row in recs(result, "bids"):
        ids = out.setdefault(str(row["id"]), set())
        ids.update(i for v in recs(row, "values") for i in strs(v, "fact_ids"))
        ids.update(strs(row, "due_fact_ids"))
    return out


LABELS = {"list_bids": "Listed the narrative proposals", "get_company_rules": "Read the company rules"}


def _call(t: HomeTurn, c: ToolCall) -> Rec:
    """What one tool call of the model is told: its result, or `{"error": ...}` (not even JSON, bad arguments, an unknown tool)."""
    names = [s["function"]["name"] for s in HOME_TOOL_SPECS]
    if c.name not in names:
        return {"error": f"unknown tool {c.name}; the tools are: {', '.join(names)}"}
    try:
        args = parse_arguments(c.arguments)
        return list_bids(t.agent, args) if c.name == "list_bids" else get_company_rules(t.agent, args)
    except ToolError as e:  # back to the model, as the bid chat's tools do
        return {"error": str(e)}


def _summary(result: Rec) -> str:
    return f"{len(recs(result, 'bids'))} bids" if "bids" in result else f"{len(recs(result, 'rules'))} rules"


def _run(t: HomeTurn, c: ToolCall, round_no: int) -> tuple[Rec, Rec]:
    """One tool call of the model: what it is told, and the event the page shows."""
    result = _call(t, c)
    ok = "error" not in result
    label = LABELS[c.name] if ok else f"{c.name} failed: {result['error']}"
    t.tlog.tool(name=c.name, round_no=round_no, args=parsed_args(c), ok=ok, summary="" if not ok else _summary(result), seconds=0.0)
    return result, {"type": "tool", "name": c.name, "label": label, "ok": ok}


async def portfolio(t: HomeTurn) -> AsyncIterator[Rec]:
    """Answer a message with no bid in context. Yields `text` and `tool` events; the fact IDs the tool showed go into `t.seen`."""
    ask: list[ChatMessage] = [system_msg(HOME_SYSTEM), system_msg(PORTFOLIO), *as_messages(t.history),
                              system_msg(acting_as_note(t.acting_as)), user_msg(t.text)]
    for round_no in range(1, ROUNDS + 2):
        last = round_no > ROUNDS
        calls: list[ToolCall] = []
        said: list[str] = []
        plan = CallPlan("home_compose" if last else "home_portfolio", round_no, t.key, allow_tools=not last,
                        effort=t.effort if last else None)
        async for item in stream_logged(t.agent.model, ask, HOME_TOOL_SPECS, tlog=t.tlog, plan=plan):
            if isinstance(item, ToolCall):
                calls.append(item)
            else:
                said.append(item)
                yield {"type": "text", "delta": item}
        if not calls or last:
            return
        ask.append(assistant_calls("".join(said), calls))
        for c in calls:
            result, event = _run(t, c, round_no)
            for bid, ids in fact_ids_by_bid(result).items():
                t.seen.setdefault(bid, set()).update(ids)
            ask.append(tool_msg(c.id, result))
            yield event
