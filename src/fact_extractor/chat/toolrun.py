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
    """Run one tool call (`run_logged`), yielding each line the tool says to `ctx.progress` as a `progress` event the moment it
    is said, and the finished `ToolRun` last. The tool runs as a task, which never outlives this generator: a turn that is
    cancelled or closed while the tool runs cancels it too. `ctx.progress` is set only while the tool runs."""
    ctx = s.ctx
    lines: asyncio.Queue[str | None] = asyncio.Queue()
    ctx.progress = lines.put_nowait
    task = asyncio.ensure_future(run_logged(s, c, round_no))
    task.add_done_callback(lambda _: lines.put_nowait(None))  # after every line the tool said: the queue is in order
    try:
        while (line := await lines.get()) is not None:
            yield {"type": "progress", "name": c.name, "text": line}
        done.append(task.result())
    finally:
        ctx.progress = None
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
