"""One call of the chat model, written to the session log when it ends, and the messages a turn builds.

A call's log line says what it was for, the tool calls it asked for, its tokens (when the model reports them) and how long it
took. The model is sent every call with the same keyword arguments (`cache_key`, `allow_tools`, `effort`).
"""

from __future__ import annotations

import json
import time
from collections.abc import AsyncGenerator, Sequence
from dataclasses import dataclass, field

from ..domain.records import Rec
from ..domain.types import Json
from ..llm import ChatClient, ChatMessage, ChatUsage, ToolCall, ToolSpec
from ..text import clip_json
from .log import LlmCall, TurnLog

Item = str | ToolCall  # what a call yields to its caller: a piece of text, or a complete tool call


@dataclass
class CallPlan:
    """What a call is for and how it is sent."""

    purpose: str
    round_no: int | None = None
    cache_key: str | None = None
    allow_tools: bool = True  # False: the tool list is still sent, switched off, so the request starts the same and stays cached
    effort: str | None = None  # set: the compose call, which gets no tools at all
    extra: Rec = field(default_factory=dict)


def system_msg(content: str) -> ChatMessage:
    return {"role": "system", "content": content}


def user_msg(content: str) -> ChatMessage:
    return {"role": "user", "content": content}


def assistant_msg(content: str) -> ChatMessage:
    return {"role": "assistant", "content": content}


def tool_msg(call_id: str, result: Rec) -> ChatMessage:
    return {"role": "tool", "tool_call_id": call_id, "content": json.dumps(result, ensure_ascii=False)}


def assistant_calls(content: str, calls: Sequence[ToolCall]) -> ChatMessage:
    return {"role": "assistant", "content": content or None,
            "tool_calls": [{"id": c.id, "type": "function", "function": {"name": c.name, "arguments": c.arguments}} for c in calls]}


def parsed_args(call: ToolCall) -> Json:
    try:
        args: Json = json.loads(call.arguments or "{}")
        return args
    except ValueError:
        return {"raw": call.arguments}


async def stream_logged(model: ChatClient, messages: Sequence[ChatMessage], specs: Sequence[ToolSpec], *, tlog: TurnLog,
                        plan: CallPlan) -> AsyncGenerator[Item, None]:
    """One model call, as `model.stream`, written to the session log when it ends."""
    started = time.monotonic()
    first: float | None = None  # seconds to the first piece: a slow start and a slow stream look alike in `seconds`
    calls: list[ToolCall] = []
    chars = 0
    usage: ChatUsage | None = None
    error: str | None = None
    try:
        async for item in model.stream(messages, specs, cache_key=plan.cache_key, allow_tools=plan.allow_tools, effort=plan.effort):
            if isinstance(item, ChatUsage):
                usage = item
                continue
            if first is None:
                first = time.monotonic() - started
            if isinstance(item, ToolCall):
                calls.append(item)
            else:
                chars += len(item)
            yield item
    except Exception as e:
        error = f"{type(e).__name__}: {e}"[:300]
        raise
    finally:
        extra = {**plan.extra, **({"compose_error": error} if error and plan.extra.get("compose") else {}),
                 **({"first_token_seconds": round(first, 3)} if first is not None else {})}
        logged: list[Json] = [{"name": c.name, "args": clip_json(parsed_args(c))} for c in calls]
        tlog.llm_call(LlmCall(plan.purpose, plan.round_no, len(messages), len(specs), bool(specs) and plan.allow_tools, logged,
                              chars, time.monotonic() - started, usage, error, extra))
