"""The Anthropic chat client: the conversion of the app's OpenAI-shaped messages (deterministic, it is the cache), the request it
sends, and the stream it reads. Fakes only: no network, no model."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import anthropic
import pytest

from fact_extractor.chat.calls import assistant_calls, assistant_msg, system_msg, tool_msg, user_msg
from fact_extractor.llm import CallFailed, ToolCall
from fact_extractor.llm.anthropic_chat import AnthropicChat, convert
from fact_extractor.llm.chat import MAX_TOOL_ARGUMENTS, ChatUsage

TOOLS: Any = [{"type": "function", "function": {"name": "search", "description": "Search facts.",
                                                "parameters": {"type": "object", "properties": {"q": {"type": "string"}}}}},
              {"type": "function", "function": {"name": "get_fact", "parameters": {"type": "object", "properties": {}}}}]
CALLS = [ToolCall("c1", "search", '{"q": "date"}'), ToolCall("c2", "get_fact", "{}")]


def turn() -> list[Any]:
    """A realistic turn: system prompt, history, the state, the question, two tool calls with their results, a note, then
    the next round."""
    return [system_msg("SYSTEM"), user_msg("earlier question"), assistant_msg("earlier answer"), system_msg("STATE"), user_msg("When is the deadline?"),
            assistant_calls("", CALLS), tool_msg("c1", {"hits": [1]}), tool_msg("c2", {"fact": "x"}), system_msg("WRAP UP")]


def test_a_turn_converts_to_the_messages_api_shape() -> None:
    system, messages, tools = convert(turn(), TOOLS)
    assert system == [{"type": "text", "text": "SYSTEM", "cache_control": {"type": "ephemeral"}}]
    assert messages == [
        {"role": "user", "content": [{"type": "text", "text": "earlier question"}]},
        {"role": "assistant", "content": [{"type": "text", "text": "earlier answer"}]},
        # the state follows an assistant message: it cannot be a system message there, so it rides in the user message
        {"role": "user", "content": [{"type": "text", "text": "STATE"}, {"type": "text", "text": "When is the deadline?"}]},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "c1", "name": "search", "input": {"q": "date"}},
                                          {"type": "tool_use", "id": "c2", "name": "get_fact", "input": {}}]},
        # both results in ONE user message, as tool_result blocks
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "c1", "content": '{"hits": [1]}'},
                                     {"type": "tool_result", "tool_use_id": "c2", "content": '{"fact": "x"}'}]},
        {"role": "system", "content": "WRAP UP"},  # after tool results, last: a mid-conversation system message
    ]
    assert tools == [{"name": "search", "input_schema": TOOLS[0]["function"]["parameters"], "description": "Search facts."},
                     {"name": "get_fact", "input_schema": {"type": "object", "properties": {}}}]
    assert all("strict" not in t and "eager_input_streaming" not in t for t in tools)


def test_a_system_message_is_native_only_where_the_api_allows_it() -> None:
    base = [system_msg("S"), user_msg("q")]
    assert convert([*base, system_msg("NOTE"), assistant_msg("a")], [])[1][1] == {"role": "system", "content": "NOTE"}  # user, system, assistant
    after_assistant = convert([*base, assistant_msg("a"), system_msg("NOTE")], [])[1]  # the end of a turn: a user message instead
    assert after_assistant[-1] == {"role": "user", "content": [{"type": "text", "text": "NOTE"}]}
    before_user = convert([*base, system_msg("NOTE"), user_msg("q2")], [])[1]  # user, system, user: merged into the user messages
    assert before_user == [{"role": "user", "content": [{"type": "text", "text": "q"}, {"type": "text", "text": "NOTE"}, {"type": "text", "text": "q2"}]}]
    two = convert([*base, system_msg("A"), system_msg("B")], [])[1]  # consecutive system messages are one
    assert two[1] == {"role": "system", "content": "A\n\nB"}


def test_leading_system_messages_are_the_system_and_the_marker_is_on_the_last() -> None:
    system, messages, _ = convert([system_msg("ONE"), system_msg("TWO"), user_msg("q")], [])
    assert system == [{"type": "text", "text": "ONE"}, {"type": "text", "text": "TWO", "cache_control": {"type": "ephemeral"}}]
    assert messages == [{"role": "user", "content": [{"type": "text", "text": "q"}]}]


def test_empty_text_is_dropped_and_odd_arguments_go_back_as_raw() -> None:
    bad = ToolCall("c9", "search", "{not json")
    _, messages, _ = convert([user_msg("q"), assistant_calls("", [bad]), tool_msg("c9", {"error": "x"}), assistant_msg(""), user_msg("  ")], [])
    assert messages[1] == {"role": "assistant", "content": [{"type": "tool_use", "id": "c9", "name": "search", "input": {"raw": "{not json"}}]}
    assert len(messages) == 3  # the empty assistant message and the blank user message are gone


def test_the_conversion_is_deterministic_and_a_longer_turn_only_adds_at_the_end() -> None:
    """Caching is a prefix match: the same input is the same bytes, and adding a round never changes what came before."""
    def dump(ms: list[Any]) -> str:
        return json.dumps(convert(ms, TOOLS), ensure_ascii=False)

    assert dump(turn()) == dump(turn())
    short = turn()[:8]  # up to the tool results
    longer = [*short, assistant_calls("", [ToolCall("c3", "search", "{}")]), tool_msg("c3", {"hits": []}), system_msg("NOW ANSWER")]
    s1, m1, t1 = convert(short, TOOLS)
    s2, m2, t2 = convert(longer, TOOLS)
    assert (s1, t1) == (s2, t2)
    assert json.dumps(m2[: len(m1)]) == json.dumps(m1)


# the fake SDK

def _event(**kw: Any) -> SimpleNamespace:
    return SimpleNamespace(**kw)


def text(piece: str) -> SimpleNamespace:
    return _event(type="content_block_delta", index=0, delta=_event(type="text_delta", text=piece))


def thinking(piece: str) -> SimpleNamespace:
    return _event(type="content_block_delta", index=0, delta=_event(type="thinking_delta", thinking=piece))


def start(index: int, call_id: str, name: str) -> SimpleNamespace:
    return _event(type="content_block_start", index=index, content_block=_event(type="tool_use", id=call_id, name=name))


def args(index: int, piece: str) -> SimpleNamespace:
    return _event(type="content_block_delta", index=index, delta=_event(type="input_json_delta", partial_json=piece))


def final(stop: str = "end_turn", **usage: int) -> SimpleNamespace:
    u = {"input_tokens": 5, "cache_read_input_tokens": 100, "cache_creation_input_tokens": 20, "output_tokens": 7, **usage}
    return SimpleNamespace(stop_reason=stop, stop_details=SimpleNamespace(category="cyber"), usage=SimpleNamespace(**u))


class _Stream:
    def __init__(self, events: list[SimpleNamespace], message: SimpleNamespace, owner: _Sdk) -> None:
        self.events, self.message, self.owner = events, message, owner

    async def __aenter__(self) -> _Stream:
        return self

    async def __aexit__(self, *_: object) -> None:
        self.owner.exited.append(self.message)

    async def __aiter__(self) -> AsyncIterator[SimpleNamespace]:
        for e in self.events:
            self.owner.read += 1
            yield e

    async def get_final_message(self) -> SimpleNamespace:
        return self.message


class _Sdk:
    """An SDK whose every messages.stream() plays the next of `plays` and remembers the keyword arguments."""

    def __init__(self, *plays: tuple[list[SimpleNamespace], SimpleNamespace]) -> None:
        self.plays, self.requests, self.exited, self.read = list(plays), [], [], 0
        self.messages = self

    def stream(self, **kw: Any) -> _Stream:
        self.requests.append(kw)
        events, message = self.plays.pop(0)
        return _Stream(events, message, self)


def chat_with(*plays: tuple[list[SimpleNamespace], SimpleNamespace]) -> tuple[AnthropicChat, _Sdk]:
    chat = AnthropicChat("claude-haiku-5-5", api_key="not-a-key")
    sdk = _Sdk(*plays)
    chat._client = sdk  # type: ignore[assignment]
    return chat, sdk


async def run(chat: AnthropicChat, messages: list[Any] | None = None, tools: Any = TOOLS, **kw: Any) -> list[Any]:
    return [e async for e in chat.stream(messages or [system_msg("S"), user_msg("q")], tools, **kw)]


async def test_text_then_tool_calls_then_usage_come_out_in_order() -> None:
    events = [text("Hi "), thinking("hmm"), text("there"), start(1, "c1", "search"), args(1, '{"q":'), args(1, '"x"}'), start(2, "c2", "get_fact")]
    chat, sdk = chat_with((events, final()))
    out = await run(chat)
    assert out == ["Hi ", "there", ToolCall("c1", "search", '{"q":"x"}'), ToolCall("c2", "get_fact", "{}"),
                   ChatUsage(input_tokens=125, cached_tokens=100, output_tokens=7, cache_write_tokens=20, model="claude-haiku-5-5")]


async def test_the_request_is_the_loop_request() -> None:
    chat, sdk = chat_with(([text("x")], final()))
    await run(chat, cache_key="fxchat-1")
    (kw,) = sdk.requests
    assert kw["model"] == "claude-haiku-5-5" and kw["max_tokens"] == 8000
    assert kw["thinking"] == {"type": "disabled"} and kw["output_config"] == {"effort": "low"}
    assert kw["cache_control"] == {"type": "ephemeral"}  # the automatic marker on the conversation tail
    assert kw["system"] == [{"type": "text", "text": "S", "cache_control": {"type": "ephemeral"}}]
    assert kw["tools"] == convert([], TOOLS)[2] and kw["tool_choice"] is anthropic.omit
    assert "cache_key" not in kw and "prompt_cache_key" not in kw  # no Anthropic meaning


async def test_tools_off_still_sends_the_tools_with_tool_choice_none() -> None:
    chat, sdk = chat_with(([text("x")], final()))
    await run(chat, allow_tools=False)
    (kw,) = sdk.requests
    assert kw["tools"] == convert([], TOOLS)[2] and kw["tool_choice"] == {"type": "none"}


async def test_no_tools_in_the_list_sends_none() -> None:
    chat, sdk = chat_with(([text("x")], final()))
    await run(chat, tools=[], allow_tools=False)
    assert sdk.requests[0]["tools"] is anthropic.omit and sdk.requests[0]["tool_choice"] is anthropic.omit


async def test_the_compose_call_thinks_sends_no_tools_and_has_headroom() -> None:
    chat, sdk = chat_with(([thinking("..."), text("done")], final()))
    out = await run(chat, effort="low")
    (kw,) = sdk.requests
    assert out[0] == "done"  # thinking is never given
    assert kw["tools"] is anthropic.omit and kw["tool_choice"] is anthropic.omit
    assert kw["thinking"] == {"type": "adaptive"} and kw["output_config"] == {"effort": "low"}
    assert kw["max_tokens"] == 12000 + 8000


def runaway() -> list[SimpleNamespace]:
    return [start(0, "c1", "get_values"), args(0, '{"query":"date","'), *[args(0, " " * 4000)] * 10]


async def test_a_runaway_tool_call_is_cut_and_made_again_once() -> None:
    fine = [start(0, "c2", "get_values"), args(0, '{"query":"date"}')]
    chat, sdk = chat_with((runaway(), final()), (fine, final()))
    out = await run(chat)
    assert out == [ToolCall("c2", "get_values", '{"query":"date"}'),
                   ChatUsage(input_tokens=125, cached_tokens=100, output_tokens=7, cache_write_tokens=20, model="claude-haiku-5-5")]
    assert len(sdk.requests) == 2 and sdk.read < 12 + 2  # the first was cut where it was seen, not read to the end

    chat, sdk = chat_with((runaway(), final()), (runaway(), final()), (fine, final()))
    (cut,) = await run(chat)
    assert isinstance(cut, ToolCall) and MAX_TOOL_ARGUMENTS < len(cut.arguments) < MAX_TOOL_ARGUMENTS + 4100 and len(sdk.plays) == 1  # once only


async def test_a_runaway_after_text_is_not_made_again() -> None:
    chat, sdk = chat_with(([text("Looking. "), *runaway()], final()), ([text("never")], final()))
    out = await run(chat)
    assert out[0] == "Looking. " and isinstance(out[1], ToolCall) and len(sdk.plays) == 1


async def test_a_refusal_is_a_call_failure_with_its_category() -> None:
    chat, _ = chat_with(([text("no")], final("refusal")))
    with pytest.raises(CallFailed, match="cyber"):
        await run(chat)


async def test_a_missing_key_is_a_clear_error(monkeypatch: pytest.MonkeyPatch) -> None:
    from fact_extractor.llm import ModelUnavailable

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(ModelUnavailable, match="ANTHROPIC_API_KEY"):
        await run(AnthropicChat("claude-haiku-5-5"))


async def test_an_sdk_rate_limit_is_ours() -> None:
    import anthropic
    import httpx

    from fact_extractor.llm import RateLimited

    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    limited = anthropic.RateLimitError("slow down", response=httpx.Response(429, request=request), body=None)

    def stream(**_kw: Any) -> None:
        raise limited

    chat = AnthropicChat("claude-haiku-5-5", api_key="not-a-key")
    chat._client = SimpleNamespace(messages=SimpleNamespace(stream=stream))  # type: ignore[assignment]
    with pytest.raises(RateLimited):
        await run(chat)
