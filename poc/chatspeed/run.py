"""POC runner of docs/chat-speed-review.md: plays chat cases as `fact-extractor eval chat` does, and keeps every model
request (messages, arguments, reply, tokens, seconds) so one call can be sent again with one thing changed (`replay.py`).

    uv run python poc/chatspeed/run.py <cases.yaml> <out-dir> [--repeat N] [--only a,b] [--variant NAME[,NAME]]

Spends API tokens. The store is the worktree's own copy of the bids (`runs/`, or `--store runs-live`; not committed); the key is read from the
main checkout's `.env`. A variant changes the chat in this process only (nothing in `src/` is edited):

    gate-breakdown   the breakdown prompt says a message that asks for a change needs no parts
    parallel-breakdown  the breakdown call runs while the planner makes its first lookup round from the question alone;
                     the parts' search is added to the conversation after that round's results
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import json
import sys
import time
from collections.abc import AsyncIterator, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAIN_ENV = Path("/home/biswa/workspace/fact-extractor/.env")

from fact_extractor.eval import chat_eval  # noqa: E402
from fact_extractor.llm import ChatUsage, OpenAIChat, ToolCall  # noqa: E402
from fact_extractor.settings import Settings, apply_dotenv  # noqa: E402


class Recording:
    """The chat model, with every request and what came back written to `requests.jsonl`."""

    def __init__(self, inner: OpenAIChat, out: Path) -> None:
        self.inner = inner
        self.model = inner.model
        self.out = out
        self.calls = 0

    async def stream(self, messages: Sequence[dict], tools: Sequence[dict], *, cache_key: str | None = None,
                     allow_tools: bool = True, effort: str | None = None) -> AsyncIterator[object]:
        started = time.monotonic()
        first: float | None = None
        said: list[str] = []
        calls: list[dict] = []
        usage: dict = {}
        try:
            async for item in self.inner.stream(messages, tools, cache_key=cache_key, allow_tools=allow_tools, effort=effort):
                if first is None:
                    first = time.monotonic() - started
                if isinstance(item, ChatUsage):
                    usage = dataclasses.asdict(item)
                elif isinstance(item, ToolCall):
                    calls.append(dataclasses.asdict(item))
                else:
                    said.append(item)
                yield item
        finally:
            self.calls += 1
            rec = {"messages": list(messages), "tools": [t["function"]["name"] for t in tools], "cache_key": cache_key,
                   "allow_tools": allow_tools, "effort": effort, "said": "".join(said), "calls": calls, "usage": usage,
                   "seconds": round(time.monotonic() - started, 3), "first": round(first, 3) if first is not None else None}
            with self.out.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")


async def explore_parallel(s, ask, *, new_question=False):  # type: ignore[no-untyped-def]
    """`explore.explore` with the breakdown call running beside the planner's first lookup round (round 0 in the log)."""
    from fact_extractor.chat import explore as ex
    from fact_extractor.chat.breakdown import break_down
    from fact_extractor.chat.calls import assistant_calls, system_msg, tool_msg
    from fact_extractor.chat.planprompts import explore_prompt
    from fact_extractor.chat.toolrun import run_logged
    from fact_extractor.chat.tools import READ_TOOLS

    if not (new_question and (s.agent.settings or Settings.load()).chat_breakdown):
        async for event in ex.explore(s, ask, new_question=new_question):
            yield event
        return
    ask.append(system_msg(explore_prompt(READ_TOOLS, ex.EXPLORE_ROUNDS)))
    s.ctx.exploring, s.ctx.proposed = True, None
    try:
        start = len(ask)
        side: list = []

        async def parts() -> list:
            return [e async for e in break_down(s, side)]

        task = asyncio.create_task(parts())
        calls, said = await ex._round(s, ask, 0)
        if calls:
            ask.append(assistant_calls(said, calls))
            for c in calls:
                run = await run_logged(s, c, 0)
                ask.append(tool_msg(c.id, run.result))
                yield run.event
        for event in await task:
            yield event
        if s.ctx.proposed is not None or not calls:
            s.tlog.log("poc_planned_before_breakdown", proposed=s.ctx.proposed is not None)
            if s.ctx.proposed is None and (found := ex.parse_plan(said)):
                s.ctx.proposed = ex.written(s, said, found)
                s.ctx.proposed.findings = ""
        if s.ctx.proposed is None:
            ask += side
            pairs = ex.pairs_in(s, [c for m in ask[start:] if m.get("role") == "tool" and isinstance(c := m.get("content"), str)], set())
            if pairs:
                async for event in ex.follow(s, ask, pairs):
                    yield event
            async for event in ex.lookups(s, ask, followed=bool(pairs)):
                yield event
            if s.ctx.proposed is None:
                await ex._json_plan(s, ask)
    finally:
        s.ctx.exploring = s.ctx.proposing = False
        s.ctx.tools_run = 0


def apply_variants(names: list[str], settings: Settings) -> Settings:
    for name in names:
        if name == "gate-breakdown":
            from fact_extractor.chat import breakdown
            old = "A question that needs no parts gets none: write nothing."
            assert old in breakdown.BREAKDOWN_SYSTEM
            breakdown.BREAKDOWN_SYSTEM = breakdown.BREAKDOWN_SYSTEM.replace(old, old + (
                " A message that asks for a change to the facts (a correction, a note, a deletion, something new to record) "
                "needs no parts either: write nothing."))
        elif name == "parallel-breakdown":
            from fact_extractor.chat import turn
            turn.explore = explore_parallel  # type: ignore[assignment]
        else:
            raise SystemExit(f"unknown variant {name!r}")
    return settings


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("cases")
    p.add_argument("out")
    p.add_argument("--repeat", type=int, default=1)
    p.add_argument("--only", default="")
    p.add_argument("--parallel", type=int, default=3)
    p.add_argument("--variant", default="")
    p.add_argument("--store", default="runs")
    args = p.parse_args()
    apply_dotenv(MAIN_ENV)
    settings = apply_variants([v for v in args.variant.split(",") if v], Settings.load())
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    models = chat_eval.live_models(settings)
    rec = Recording(OpenAIChat(settings.model), out / "requests.jsonl")
    models = dataclasses.replace(models, model=rec)
    only = [x.strip() for x in args.only.split(",") if x.strip()] or None
    options = chat_eval.RunOptions(only=only, repeat=args.repeat, parallel=args.parallel, out=out)
    results = asyncio.run(chat_eval.run(ROOT / args.store, args.cases, settings, options=options, models=models,
                                        on_result=lambda r: print(f"{'pass' if r.passed else 'FAIL'} {r.case} {r.messages} messages, "
                                                                  f"{r.seconds}s, {r.llm_calls} calls", file=sys.stderr)))
    print(chat_eval.report(results))
    # the write-up's own calls (summarise): they go to the summary service's CallLog, not to the chat session log
    side = [{"purpose": e.purpose, "seconds": e.seconds, "input_tokens": e.usage.input_tokens, "cached_tokens": e.usage.cached_tokens,
             "output_tokens": e.usage.output_tokens, "cost_usd": e.cost_usd, "error": e.error} for e in models.summaries.log.entries]
    (out / "writeup_calls.json").write_text(json.dumps(side, indent=1), encoding="utf-8")
    print(f"write-up calls outside the session log: {len(side)}, ${sum(c['cost_usd'] or 0 for c in side):.4f}")
    print(f"\nchat-model calls this run: {rec.calls}; logs in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
