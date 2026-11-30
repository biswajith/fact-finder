"""Running one tool call of a turn and recording it: in the reply's list of steps and in the session log."""

from __future__ import annotations

import time

from ..llm import ToolCall
from ..text import clip_json
from .calls import parsed_args
from .state import TurnState
from .tools import PLANNING_TOOLS, ToolRun, run_tool, summary_of


async def run_logged(s: TurnState, c: ToolCall, round_no: int) -> ToolRun:
    started = time.monotonic()
    run = await run_tool(s.ctx, c)
    ok = bool(run.event["ok"])
    if ok and c.name not in PLANNING_TOOLS:
        s.ctx.tools_run += 1
    args = clip_json(parsed_args(c))
    summary = summary_of(run.result)
    s.steps.append({"name": c.name, "label": run.event["label"], "ok": ok, "args": args, "summary": summary})
    s.tlog.tool(name=c.name, round_no=round_no, args=args, ok=ok, summary=summary, seconds=time.monotonic() - started)
    return run
