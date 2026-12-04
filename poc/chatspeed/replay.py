"""POC of docs/chat-speed-review.md: send one recorded model request again with one thing changed, and print what it cost.

    uv run python poc/chatspeed/replay.py <requests.jsonl> <kind> <experiment> [--match TEXT] [--times N] [--show CHARS]

`kind` picks the recorded requests: breakdown, compose, propose (the explore round that called propose_plan), loop
(a round of a running plan that called tools; `--called NAME` keeps those that called that tool).
`--match` keeps those whose customer message holds TEXT; the first match is sent.

Experiments:
    same                 the request as recorded (a control for the day's speed)
    tools-effort         compose with the tool list sent, tool_choice none and reasoning effort low: does the API take it?
    tools-effort-auto    the same with tool_choice left out (tools allowed): DECISIONS 9.6 says HTTP 400
    compose-cached       compose with no reasoning, the tool list sent and switched off (the loop's own cached prefix)
    effort=<e>           the request with another reasoning effort (none, minimal, low, medium)
    edit                 the request with --old words of a system message replaced by --new (a prompt wording tried on
                         one recorded call)
    lean-findings        the propose round with one sentence added to the explore prompt: a plan that changes nothing and
                         assumes nothing leaves findings empty
Each call spends API tokens: one call per `--times`.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path

from fact_extractor.chat.breakdown import BREAKDOWN_SYSTEM
from fact_extractor.chat.prompt import COMPOSE_INSTRUCTION
from fact_extractor.chat.tools import PLAN_TOOL_SPECS
from fact_extractor.llm import ChatUsage, OpenAIChat, ToolCall
from fact_extractor.llm.cost import CHAT, estimate
from fact_extractor.settings import Settings, apply_dotenv

MAIN_ENV = Path("/home/biswa/workspace/fact-extractor/.env")
LEAN_OLD = "Call propose_plan as soon as you know enough to plan; you do not need to find the answer yet."
LEAN_NEW = (LEAN_OLD + " A plan that changes nothing and assumes nothing is carried out with your lookups still in view, so "
            "leave its findings empty.")


def kind_of(r: dict) -> str:
    msgs = r["messages"]
    if msgs and msgs[0].get("content") == BREAKDOWN_SYSTEM:
        return "breakdown"
    if any(m.get("role") == "system" and "Carry out this plan in order" in str(m.get("content")) for m in msgs) and r["calls"]:
        return "loop"
    if msgs and msgs[-1].get("content") == COMPOSE_INSTRUCTION:
        return "compose"
    if any(c["name"] == "propose_plan" for c in r["calls"]):
        return "propose"
    return "other"


def customer(r: dict) -> str:
    users = [m["content"] for m in r["messages"] if m.get("role") == "user" and m.get("content") != COMPOSE_INSTRUCTION]
    return str(users[-1]) if users else ""


async def send(model: OpenAIChat, messages: list, tools: list, **kw: object) -> dict:
    started = time.monotonic()
    first = None
    said: list[str] = []
    calls: list[ToolCall] = []
    usage = ChatUsage()
    async for item in model.stream(messages, tools, **kw):  # type: ignore[arg-type]
        if first is None:
            first = time.monotonic() - started
        if isinstance(item, ChatUsage):
            usage = item
        elif isinstance(item, ToolCall):
            calls.append(item)
        else:
            said.append(item)
    return {"seconds": time.monotonic() - started, "first": first, "said": "".join(said), "calls": calls, "usage": usage}


async def raw(model: OpenAIChat, messages: list, *, cache_key: str | None, tool_choice: str | None) -> dict:
    """Chat Completions sent here, not through OpenAIChat, which never sends tools together with an effort."""
    import openai

    started = time.monotonic()
    try:
        done = await model._sdk().chat.completions.create(
            model=model.model, messages=messages, reasoning_effort="low", max_completion_tokens=12000,
            tools=list(PLAN_TOOL_SPECS), tool_choice=tool_choice or openai.omit, prompt_cache_key=cache_key or openai.omit)
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"[:600], "seconds": time.monotonic() - started}
    u = done.usage
    details = u.prompt_tokens_details if u else None
    return {"seconds": time.monotonic() - started, "first": None, "said": done.choices[0].message.content or "",
            "calls": done.choices[0].message.tool_calls or [],
            "usage": ChatUsage(u.prompt_tokens if u else None, details.cached_tokens if details else None,
                               u.completion_tokens if u else None, model.model)}


async def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("requests")
    p.add_argument("kind")
    p.add_argument("experiment")
    p.add_argument("--match", default="")
    p.add_argument("--times", type=int, default=1)
    p.add_argument("--show", type=int, default=700)
    p.add_argument("--nth", type=int, default=0, help="which of the matching requests (0 is the first)")
    p.add_argument("--called", default="", help="keep the requests whose reply called this tool")
    p.add_argument("--old", default="", help="experiment edit: the words of a system message to replace")
    p.add_argument("--new", default="", help="experiment edit: what replaces them")
    args = p.parse_args()
    apply_dotenv(MAIN_ENV)
    found = [r for line in Path(args.requests).read_text(encoding="utf-8").splitlines()
             if (r := json.loads(line)) and kind_of(r) == args.kind and args.match.lower() in customer(r).lower()
             and (not args.called or any(c["name"] == args.called for c in r["calls"]))]
    if not found:
        raise SystemExit("no recorded request matches")
    if args.nth < 0:  # list the matches, send nothing
        for i, f in enumerate(found):
            print(i, f["usage"].get("input_tokens"), f["seconds"], [c["name"] for c in f["calls"]], customer(f)[:50])
        return 0
    r = found[min(args.nth, len(found) - 1)]
    u0 = r["usage"]
    print(f"RECORDED {args.kind} for {customer(r)[:70]!r}: {r['seconds']}s first {r['first']} in {u0.get('input_tokens')} "
          f"cached {u0.get('cached_tokens')} out {u0.get('output_tokens')} effort {r['effort']} | {len(found)} match")
    print("   recorded text:", r["said"][:args.show].replace("\n", " | "))
    for c in r["calls"]:
        print("   recorded call:", c["name"], c["arguments"][:args.show])
    model = OpenAIChat(Settings.load().model)
    for n in range(args.times):
        messages = [dict(m) for m in r["messages"]]
        exp = args.experiment
        if exp == "same":
            out = await send(model, messages, PLAN_TOOL_SPECS if r["tools"] else [], cache_key=r["cache_key"],
                             allow_tools=r["allow_tools"], effort=r["effort"])
        elif exp == "tools-effort":
            out = await raw(model, messages, cache_key=r["cache_key"], tool_choice="none")
        elif exp == "tools-effort-auto":
            out = await raw(model, messages, cache_key=r["cache_key"], tool_choice=None)
        elif exp == "compose-cached":
            out = await send(model, messages, PLAN_TOOL_SPECS, cache_key=r["cache_key"], allow_tools=False, effort=None)
        elif exp.startswith("effort="):
            out = await send(model, messages, [], cache_key=r["cache_key"], allow_tools=True, effort=exp.split("=", 1)[1])
        elif exp == "lean-findings":
            hit = [m for m in messages if m.get("role") == "system" and LEAN_OLD in str(m.get("content"))]
            if not hit:
                raise SystemExit("the explore prompt was not found in the request")
            hit[0]["content"] = hit[0]["content"].replace(LEAN_OLD, LEAN_NEW)
            out = await send(model, messages, PLAN_TOOL_SPECS, cache_key=r["cache_key"], allow_tools=True, effort=None)
        elif exp == "edit":
            hit = [m for m in messages if m.get("role") == "system" and args.old in str(m.get("content"))]
            if not hit:
                raise SystemExit("no system message holds the words to replace")
            hit[-1]["content"] = hit[-1]["content"].replace(args.old, args.new)
            out = await send(model, messages, PLAN_TOOL_SPECS if r["tools"] else [], cache_key=r["cache_key"],
                             allow_tools=r["allow_tools"], effort=r["effort"])
        else:
            raise SystemExit(f"unknown experiment {exp!r}")
        if "error" in out:
            print(f"#{n + 1} {exp}: ERROR after {out['seconds']:.1f}s: {out['error']}")
            continue
        u = out["usage"]
        usd = estimate(CHAT, model.model, u.input_tokens, cached_tokens=u.cached_tokens, output_tokens=u.output_tokens)
        first = f"{out['first']:.2f}" if out["first"] is not None else "-"
        print(f"#{n + 1} {exp}: {out['seconds']:.2f}s first {first} in {u.input_tokens} cached {u.cached_tokens} out {u.output_tokens} "
              f"${usd or 0:.5f}")
        print("   text:", out["said"][:args.show].replace("\n", " | "))
        for c in out["calls"]:
            name = getattr(c, "name", None) or c.function.name
            arguments = getattr(c, "arguments", None) or c.function.arguments
            print("   call:", name, arguments[:args.show])
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
