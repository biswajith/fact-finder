"""Running one tool call of a turn and recording it: in the reply's list of steps and in the session log."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncGenerator

from ..domain.records import Rec
from ..llm import ToolCall
from ..text import clip_json
from .calls import parsed_args
from .state import TurnState
from .tools import PLANNING_TOOLS, ToolRun, run_tool, summary_of


async def run_logged(s: TurnState, c: ToolCall, round_no: int) -> ToolRun:
    started = time.monotonic()
    run = await run_tool(s.ctx, c)
    ok = bool(run.event["ok"])
    if c.name not in PLANNING_TOOLS:
        s.ctx.tools_run += 1
    args = clip_json(parsed_args(c))
    summary = summary_of(run.result)
    s.steps.append({"name": c.name, "label": run.event["label"], "ok": ok, "args": args, "summary": summary})
    s.tlog.tool(name=c.name, round_no=round_no, args=args, ok=ok, summary=summary, seconds=time.monotonic() - started)
    return run


async def run_with_progress(s: TurnState, c: ToolCall, round_no: int, *, done: list[ToolRun]) -> AsyncGenerator[Rec]:
    """Run one tool call (`run_logged`), yielding each line the tool says to `ctx.progress` as a `progress` event and each event of
    the outline as it is built (`ctx.build`) as an `outline_build` event, the moment each is told and in the order told, and the
    finished `ToolRun` last. The tool runs as a task, which never outlives this generator: a turn that is cancelled or closed while the
    tool runs cancels it too. `ctx.progress` and `ctx.build` are set only while the tool runs."""
    ctx = s.ctx
    told: asyncio.Queue[Rec | None] = asyncio.Queue()
    ctx.progress = lambda line: told.put_nowait({"type": "progress", "name": c.name, "text": line})
    ctx.build = lambda event: told.put_nowait({"type": "outline_build", "name": c.name, "event": event})
    task = asyncio.ensure_future(run_logged(s, c, round_no))
    task.add_done_callback(lambda _: told.put_nowait(None))  # after everything the tool told: the queue is in order
    try:
        while (event := await told.get()) is not None:
            yield event
        done.append(task.result())
    finally:
        ctx.progress = ctx.build = None
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
