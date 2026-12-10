"""llm/: the client layer, tested with fakes only. The wire body of the extraction client is pinned here
(`test_the_extraction_client_sends_exactly_this_body`); here are the retry policy, the cost table, the call log, the other clients and the `Scripted` fake."""

from __future__ import annotations

import asyncio
import base64
import dataclasses
import inspect
import sys
from collections.abc import AsyncIterator, Callable
from types import SimpleNamespace

import httpx
import openai
import pytest

from fact_extractor.domain.usage import Usage
from fact_extractor.llm import (
    CallFailed,
    CallLog,
    Logged,
    ModelUnavailable,
    OpenAIChat,
    OpenAIClient,
    OpenAICompletion,
    OpenAIDecisionsClient,
    RateLimited,
    Request,
    Response,
    RetryPolicy,
    Scripted,
    ToolCall,
    call_with_retry,
    cost,
    estimate,
    purpose_of,
)
from fact_extractor.llm.anthropic_chat import AnthropicChat
from fact_extractor.llm.anthropic_text import AnthropicClient, AnthropicCompletion, AnthropicPicture
from fact_extractor.llm import embed as E
from fact_extractor.llm.chat import ChatUsage
from fact_extractor.llm.cost import CHAT, DECISIONS
from fact_extractor.llm.embed import OpenAIEmbedder
from fact_extractor.llm.openai_client import effort_param
from fact_extractor.llm.picture import OpenAIPicture, PictureCall, data_url


REQ = Request("SYSTEM", "DOCUMENT", "TASK LABEL3\nids", "low", 100, "k")


# --- retry ------------------------------------------------------------------------------------


async def _no_wait(_seconds: float) -> None:
    return None


def _flaky(*outcomes: Exception | str):
    calls = []

    async def attempt() -> str:
        calls.append(1)
        out = outcomes[len(calls) - 1]
        if isinstance(out, Exception):
            raise out
        return out

    return attempt, calls


async def test_rate_limits_back_off_and_then_succeed(monkeypatch: pytest.MonkeyPatch) -> None:
    waits: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)
    attempt, calls = _flaky(RateLimited(), RateLimited(), RateLimited(), "ok")
    out = await call_with_retry(attempt, RetryPolicy(backoff_base=1.0))
    assert (out.value, out.retries, len(calls)) == ("ok", 3, 4)
    assert waits == [1.0, 2.0, 4.0]


async def test_rate_limit_retries_run_out_after_five(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(asyncio, "sleep", _no_wait)
    attempt, calls = _flaky(*[RateLimited()] * 10)
    with pytest.raises(CallFailed, match="rate limited too many times"):
        await call_with_retry(attempt, RetryPolicy(backoff_base=0))
    assert len(calls) == 6  # the first try and five retries


async def test_any_other_failure_is_retried_once_and_the_reason_is_reported() -> None:
    notes: list[str] = []
    attempt, calls = _flaky(CallFailed("boom"), "ok")
    out = await call_with_retry(attempt, on_retry=notes.append)
    assert (out.value, out.retries, notes) == ("ok", 1, ["retrying after error: boom"])
    attempt, calls = _flaky(CallFailed("boom"), CallFailed("again"), "never")
    with pytest.raises(CallFailed, match="again"):
        await call_with_retry(attempt)
    assert len(calls) == 2


async def test_a_slow_attempt_is_a_timeout_and_a_failure() -> None:
    async def slow() -> str:
        await asyncio.sleep(5)
        return "late"

    with pytest.raises(CallFailed, match="timeout"):
        await call_with_retry(slow, RetryPolicy(timeout=0.01))


# --- cost and the log -------------------------------------------------------------------------


def test_cost_prices_cached_and_uncached_input_and_output() -> None:
    usage = Usage(input_tokens=200_000, cached_tokens=80_000, output_tokens=20_000)
    assert cost(usage, "gpt-6-luna") == pytest.approx((120_000 * 0.10 + 80_000 * 0.01 + 20_000 * 0.50) / 1_000_000)
    assert cost(usage, "unknown-model") is None


def test_cost_uses_the_long_context_factors_above_the_threshold() -> None:
    big = Usage(input_tokens=300_000, cached_tokens=0, output_tokens=10_000)
    assert cost(big, "gpt-6-luna") == pytest.approx((300_000 * 0.10 * 2 + 10_000 * 0.50 * 1.5) / 1_000_000)


def test_cache_writes_are_priced_at_the_write_rate_and_never_as_input() -> None:
    usage = Usage(input_tokens=60_000, cached_tokens=30_000, output_tokens=2_000, cache_write_tokens=20_000)
    assert cost(usage, "claude-haiku-5-5") == pytest.approx(
        (10_000 * 0.10 + 30_000 * 0.01 + 20_000 * 0.125 + 2_000 * 0.50) / 1_000_000)
    # a price with no write rate (OpenAI) bills writes as input
    assert cost(usage, "gpt-6-luna") == pytest.approx((30_000 * 0.10 + 30_000 * 0.01 + 2_000 * 0.50) / 1_000_000)


def test_haiku_over_100k_input_tokens_costs_five_times_for_the_whole_request() -> None:
    usage = Usage(input_tokens=150_000, cached_tokens=100_000, output_tokens=1_000, cache_write_tokens=20_000)
    assert cost(usage, "claude-haiku-5-5") == pytest.approx(
        (30_000 * 0.10 * 5 + 100_000 * 0.01 * 5 + 20_000 * 0.125 * 5 + 1_000 * 0.50 * 5) / 1_000_000)
    assert cost(Usage(input_tokens=100_000, output_tokens=1_000), "claude-haiku-5-5") == pytest.approx(
        (100_000 * 0.10 + 1_000 * 0.50) / 1_000_000)


def test_the_factory_builds_the_clients_of_the_chosen_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "not-a-real-key")  # the SDK clients check for one when built; no call is made
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    from fact_extractor.llm import OpenAIChat, OpenAIClient, OpenAICompletion, providers
    from fact_extractor.llm.anthropic_chat import AnthropicChat
    from fact_extractor.llm.anthropic_text import AnthropicClient, AnthropicCompletion, AnthropicPicture
    from fact_extractor.settings import Settings

    s = Settings(model="gpt-6-luna")
    assert isinstance(providers.reader(s), OpenAIClient) and providers.reader(s, "gpt-x").model == "gpt-x"
    assert isinstance(providers.chat(s), OpenAIChat) and providers.chat(s).model == "gpt-6-luna"
    assert isinstance(providers.completion(s, log=CallLog()), OpenAICompletion)
    assert isinstance(providers.picture(s), OpenAIPicture)
    a = Settings(provider="anthropic", model="claude-haiku-5-5")
    assert isinstance(providers.reader(a), AnthropicClient) and providers.reader(a).model == "claude-haiku-5-5"
    assert isinstance(providers.chat(a), AnthropicChat) and providers.chat(a).model == "claude-haiku-5-5"
    assert isinstance(providers.completion(a, log=CallLog()), AnthropicCompletion)
    assert isinstance(providers.picture(a), AnthropicPicture)


def test_decisions_are_priced_on_input_only() -> None:
    assert estimate(DECISIONS, "gpt-6-luna", 1_000_000) == pytest.approx(0.10)
    assert estimate(DECISIONS, "gpt-6-luna", None) is None
    assert CHAT["gpt-6-luna"].cached_input == 0.01


async def test_a_call_cut_off_by_a_timeout_is_logged() -> None:
    class Slow:
        async def complete(self, request: Request, on_text: Callable[[str], None]) -> Response:
            await asyncio.sleep(5)
            return Response("late", False, Usage())

    log = CallLog()
    logged = Logged(Slow(), log, model="gpt-6-luna", purpose=purpose_of)
    with pytest.raises(CallFailed, match="timeout"):
        await call_with_retry(lambda: logged.complete(REQ, lambda _t: None), RetryPolicy(timeout=0.02, error_retries=0))
    assert len(log.entries) == 1 and log.entries[0].error.startswith("cancelled")
    assert log.failed() == log.entries


async def test_a_logged_client_records_each_call_and_its_failures() -> None:
    log = CallLog()
    client = Scripted({"LABEL3": "x|R\nEND|1\n", "STATE1": CallFailed("down")})
    logged = Logged(client, log, model="gpt-6-luna", purpose=lambda r: r.task.split("\n")[0].removeprefix("TASK "))
    await logged.complete(REQ, lambda _t: None)
    with pytest.raises(CallFailed):
        await logged.complete(Request("S", "D", "TASK STATE1\nids"), lambda _t: None)
    assert [e.purpose for e in log.entries] == ["LABEL3", "STATE1"]
    assert log.entries[0].cost_usd is not None and log.entries[1].error == "CallFailed: down"
    assert [e.purpose for e in log.failed()] == ["STATE1"]
    assert log.total_cost() == pytest.approx(log.entries[0].cost_usd or 0.0)
    assert log.totals().input_tokens == log.entries[0].usage.input_tokens


# --- the extraction client --------------------------------------------------------------------


class _Stream:
    def __init__(self, chunks: list[SimpleNamespace]) -> None:
        self._chunks = chunks

    def __aiter__(self) -> AsyncIterator[SimpleNamespace]:
        return self._gen()

    async def _gen(self) -> AsyncIterator[SimpleNamespace]:
        for c in self._chunks:
            yield c


def _chunk(text: str | None = None, finish: str | None = None, usage: SimpleNamespace | None = None) -> SimpleNamespace:
    choices = [] if text is None and finish is None else [
        SimpleNamespace(delta=SimpleNamespace(content=text, tool_calls=None), finish_reason=finish)]
    return SimpleNamespace(choices=choices, usage=usage)


def _fake_sdk(chunks: list[SimpleNamespace] | Exception, seen: dict[str, object]) -> object:
    class Completions:
        async def create(self, **kw: object) -> object:
            seen.update(kw)
            if isinstance(chunks, Exception):
                raise chunks
            return _Stream(chunks)

    return SimpleNamespace(chat=SimpleNamespace(completions=Completions()))


async def test_the_client_streams_text_and_reads_usage_and_truncation() -> None:
    seen: dict[str, object] = {}
    usage = SimpleNamespace(prompt_tokens=100, completion_tokens=7, prompt_tokens_details=SimpleNamespace(cached_tokens=60))
    client = OpenAIClient("m", api_key="not-a-key")
    client.client = _fake_sdk([_chunk("ab"), _chunk("cd", "length"), _chunk(usage=usage)], seen)  # type: ignore[assignment]
    pieces: list[str] = []
    r = await client.complete(REQ, pieces.append)
    assert (r.text, r.truncated, pieces) == ("abcd", True, ["ab", "cd"])
    assert (r.usage.input_tokens, r.usage.cached_tokens, r.usage.output_tokens) == (100, 60, 7)
    assert seen["prompt_cache_key"] == "k" and seen["stream"] is True and seen["reasoning_effort"] == "low"


async def test_the_extraction_client_sends_exactly_this_body() -> None:
    seen: dict[str, object] = {}
    client = OpenAIClient("m", api_key="not-a-key")
    client.client = _fake_sdk([], seen)  # type: ignore[assignment]
    await client.complete(Request("SYSTEM", "DOCUMENT", "TASK X", "low", 123, "key-1"), lambda _t: None)
    assert seen == {"model": "m", "messages": [{"role": "system", "content": "SYSTEM"}, {"role": "user", "content": "DOCUMENT"},
                                                {"role": "user", "content": "TASK X"}],
                    "max_completion_tokens": 123, "prompt_cache_key": "key-1", "reasoning_effort": "low", "stream": True,
                    "stream_options": {"include_usage": True}}


async def test_a_request_with_a_schema_asks_for_strict_json_and_one_without_sends_no_format() -> None:
    seen: dict[str, object] = {}
    client = OpenAIClient("m", api_key="not-a-key")
    client.client = _fake_sdk([_chunk("{}")], seen)  # type: ignore[assignment]
    schema: dict[str, object] = {"type": "object", "properties": {}, "required": [], "additionalProperties": False}
    await client.complete(dataclasses.replace(REQ, schema=schema), lambda _t: None)
    assert seen["response_format"] == {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema, "strict": True}}
    seen.clear()
    await client.complete(REQ, lambda _t: None)
    assert "response_format" not in seen


async def test_the_client_maps_sdk_errors_to_ours() -> None:
    request = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    limited = openai.RateLimitError("slow down", response=httpx.Response(429, request=request), body=None)
    broken = openai.APIConnectionError(request=request)
    for error, want in ((limited, RateLimited), (broken, CallFailed)):
        client = OpenAIClient("m", api_key="not-a-key")
        client.client = _fake_sdk(error, {})  # type: ignore[assignment]
        with pytest.raises(want):
            await client.complete(REQ, lambda _t: None)


def test_the_sdk_never_retries_and_an_unknown_effort_is_refused() -> None:
    assert OpenAIClient("m", api_key="not-a-key").client.max_retries == 0
    assert effort_param("none") == "none"
    with pytest.raises(ValueError, match="unknown reasoning effort"):
        effort_param("extreme")


# --- chat and completion ----------------------------------------------------------------------


def _delta(content: str | None = None, calls: list[SimpleNamespace] | None = None) -> SimpleNamespace:
    return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=content, tool_calls=calls), finish_reason=None)], usage=None)


def _tc(index: int, call_id: str | None, name: str | None, args: str | None) -> SimpleNamespace:
    return SimpleNamespace(index=index, id=call_id, function=SimpleNamespace(name=name, arguments=args))


async def test_the_chat_assembles_tool_calls_and_reports_usage() -> None:
    seen: dict[str, object] = {}
    usage = SimpleNamespace(prompt_tokens=50, completion_tokens=5, prompt_tokens_details=None)
    chunks = [_delta("Hi "), _delta(calls=[_tc(0, "c1", "search", '{"q":')]), _delta(calls=[_tc(0, None, None, '"x"}')]),
              _delta(calls=[_tc(1, None, "get_fact", "{}")]), SimpleNamespace(choices=[], usage=usage)]
    chat = OpenAIChat("m", api_key="not-a-key")
    chat._client = _fake_sdk(chunks, seen)  # type: ignore[assignment]
    tools = [{"type": "function", "function": {"name": "search", "parameters": {}}}]
    events = [e async for e in chat.stream([{"role": "user", "content": "q"}], tools, cache_key="fxchat-1", allow_tools=False)]  # type: ignore[arg-type]
    assert events[0] == "Hi "
    assert events[1] == ToolCall("c1", "search", '{"q":"x"}')
    assert events[2].name == "get_fact" and events[2].id.startswith("call_")  # type: ignore[union-attr]
    assert events[3] == ChatUsage(50, 0, 5, "m")
    assert seen["tool_choice"] == "none" and seen["tools"] == tools and seen["prompt_cache_key"] == "fxchat-1"
    assert seen["reasoning_effort"] == "none" and seen["max_completion_tokens"] == 8000



class _Streams:
    """An SDK whose every create() plays the next of `streams`, and remembers whether each was closed."""

    def __init__(self, *streams: list[SimpleNamespace]) -> None:
        self.streams = list(streams)
        self.closed: list[bool] = []

    @property
    def chat(self) -> SimpleNamespace:
        return SimpleNamespace(completions=self)

    async def create(self, **_kw: object) -> object:
        chunks, at = self.streams.pop(0), len(self.closed)
        self.closed.append(False)
        sdk = self

        class Stream:
            def __aiter__(self):  # type: ignore[no-untyped-def]
                return self._gen()

            async def _gen(self):  # type: ignore[no-untyped-def]
                for c in chunks:
                    yield c

            async def close(self) -> None:
                sdk.closed[at] = True

        return Stream()


async def test_a_runaway_tool_call_is_cut_and_made_again_once() -> None:
    usage = SimpleNamespace(prompt_tokens=50, completion_tokens=5, prompt_tokens_details=None)
    runaway = [_delta(calls=[_tc(0, "c1", "get_values", '{"query":"date","')])] + [_delta(calls=[_tc(0, None, None, " " * 4000)])] * 10
    fine = [_delta(calls=[_tc(0, "c2", "get_values", '{"query":"date"}')]), SimpleNamespace(choices=[], usage=usage)]
    chat = OpenAIChat("m", api_key="not-a-key")
    chat._client = sdk = _Streams(runaway, fine)  # type: ignore[assignment]
    events = [e async for e in chat.stream([{"role": "user", "content": "q"}], [])]
    assert events == [ToolCall("c2", "get_values", '{"query":"date"}'), ChatUsage(50, 0, 5, "m")]
    assert sdk.closed == [True, False]  # cut where it was seen, not read to the end

    chat._client = sdk = _Streams(runaway, runaway, fine)  # type: ignore[assignment]
    (cut,) = [e async for e in chat.stream([{"role": "user", "content": "q"}], [])]
    assert isinstance(cut, ToolCall) and 16_000 < len(cut.arguments) < 20_100 and len(sdk.streams) == 1  # made again once only


async def test_a_runaway_tool_call_after_text_is_not_made_again() -> None:
    runaway = [_delta("Looking. ")] + [_delta(calls=[_tc(0, "c1", "search", " " * 4000)])] * 10
    chat = OpenAIChat("m", api_key="not-a-key")
    chat._client = sdk = _Streams(runaway, [_delta("never")])  # type: ignore[assignment]
    events = [e async for e in chat.stream([{"role": "user", "content": "q"}], [])]
    assert events[0] == "Looking. " and isinstance(events[1], ToolCall) and len(sdk.streams) == 1

async def test_the_compose_call_sends_no_tools_and_has_its_own_budget() -> None:
    seen: dict[str, object] = {}
    chat = OpenAIChat("m", api_key="not-a-key")
    chat._client = _fake_sdk([_delta("done")], seen)  # type: ignore[assignment]
    tools = [{"type": "function", "function": {"name": "search", "parameters": {}}}]
    _ = [e async for e in chat.stream([{"role": "user", "content": "q"}], tools, effort="low")]  # type: ignore[arg-type]
    assert seen["tools"] is openai.omit and seen["tool_choice"] is openai.omit
    assert seen["reasoning_effort"] == "low" and seen["max_completion_tokens"] == 12000


async def test_a_missing_key_is_a_clear_error_not_an_sdk_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ModelUnavailable, match="OPENAI_API_KEY"):
        _ = [e async for e in OpenAIChat("m").stream([], [])]
    with pytest.raises(ModelUnavailable):
        await OpenAICompletion("m").ask("s", "u")


async def test_completion_sends_system_and_user_at_low_effort() -> None:
    seen: dict[str, object] = {}
    usage = SimpleNamespace(prompt_tokens=500, completion_tokens=7, prompt_tokens_details=SimpleNamespace(cached_tokens=400))
    reply = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="answer"))], usage=usage)

    class Completions:
        async def create(self, **kw: object) -> SimpleNamespace:
            seen.update(kw)
            return reply

    c = OpenAICompletion("m", api_key="not-a-key")
    c._client = SimpleNamespace(chat=SimpleNamespace(completions=Completions()))  # type: ignore[assignment]
    assert await c.ask("sys", "user", "SUMMARY buyer") == "answer"
    [entry] = c.log.entries  # every call is in the call log, with its tokens
    assert (entry.purpose, entry.usage.input_tokens, entry.usage.cached_tokens, entry.usage.output_tokens) == ("SUMMARY buyer", 500, 400, 7)
    assert seen["messages"] == [{"role": "system", "content": "sys"}, {"role": "user", "content": "user"}]
    assert seen["reasoning_effort"] == "low" and seen["max_completion_tokens"] == 8000
    await c.ask("sys", "user", "OUTLINE", max_tokens=20000)
    assert seen["max_completion_tokens"] == 20000


# --- decisions --------------------------------------------------------------------------------


class _Recorder:
    """Stands in for the langchain client: records the request, answers with fixed probabilities."""

    def __init__(self, pick: str | None = None, probability: float = 0.9) -> None:
        self.requests: list[dict[str, object]] = []
        self.pick, self.probability = pick, probability

    async def ainvoke(self, request):  # type: ignore[no-untyped-def]
        from langchain_openai.decisions import ChoiceAnswer, DecisionResponse, PredicateAnswer, Usage as DUsage

        self.requests.append({
            "input": [m.content for m in request["input"]],
            "questions": {k: {"type": type(q).__name__, "instructions": q.instructions,
                              "choices": sorted(getattr(q, "choices", None) or [])} for k, q in request["questions"].items()},
        })
        answers = {}
        for k, q in request["questions"].items():
            if self.pick is not None:
                labels = list(q.choices)
                probs = {c: (0.9 if c == self.pick else 0.1 / (len(labels) - 1)) for c in labels}
                answers[k] = ChoiceAnswer(type="choice", choice=self.pick, probabilities=probs, confidence=0.9)
            else:
                answers[k] = PredicateAnswer(type="predicate", probability=self.probability)
        return DecisionResponse(model="gpt-6-luna", answers=answers, usage=DUsage(input_tokens=10))


async def test_choice_sends_the_inputs_and_one_choice_question_and_reads_the_answer() -> None:
    from fact_extractor.chat import planprompts as P
    rec = _Recorder(pick="approve")
    client = OpenAIDecisionsClient("gpt-6-luna", invoker=rec)
    inputs = ["RECENT CONVERSATION\n(none)", "PLAN\nPlan:\n1. Change the due date in [f_x]", "CUSTOMER REPLY\nyes, go ahead"]
    got = await client.choice(inputs, P.FEEDBACK_INSTRUCTIONS, P.FEEDBACK_CHOICES)
    assert (got.choice, got.confidence) == ("approve", 0.9)
    assert got.probabilities["approve"] == 0.9 and got.call.input_tokens == 10 and got.call.response is not None
    assert rec.requests == [{"input": inputs, "questions": {"q": {"type": "Choice", "instructions": P.FEEDBACK_INSTRUCTIONS,
                                                                  "choices": sorted(P.FEEDBACK_CHOICES)}}}]


async def test_choice_refuses_an_answer_that_is_not_one_of_the_choices() -> None:
    client = OpenAIDecisionsClient("gpt-6-luna", invoker=_Recorder(pick="elsewhere"))
    with pytest.raises(CallFailed, match="no usable choice"):
        await client.choice(["x"], "pick", {"a": "first", "b": "second"})


async def test_predicates_ask_one_question_each_and_read_their_probabilities() -> None:
    rec = _Recorder(probability=0.7)
    got = await OpenAIDecisionsClient("gpt-6-luna", invoker=rec).predicates(["NEW: x"], {"q0": "Does A hold?", "q1": "Does B hold?"})
    assert got.probabilities == {"q0": 0.7, "q1": 0.7}
    assert rec.requests[0]["input"] == ["NEW: x"]
    assert list(rec.requests[0]["questions"]) == ["q0", "q1"]  # type: ignore[call-overload]


async def test_a_decisions_rate_limit_is_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(asyncio, "sleep", _no_wait)
    request = httpx.Request("POST", "https://api.openai.com/v1/decisions")
    limited = openai.RateLimitError("slow", response=httpx.Response(429, request=request), body=None)
    inner = _Recorder(probability=0.5)
    state = {"n": 0}

    class Flaky:
        async def ainvoke(self, request):  # type: ignore[no-untyped-def]
            state["n"] += 1
            if state["n"] == 1:
                raise limited
            return await inner.ainvoke(request)

    got = await OpenAIDecisionsClient("gpt-6-luna", invoker=Flaky(), policy=RetryPolicy(backoff_base=0)).predicates(["x"], {"q0": "?"})
    assert got.probabilities == {"q0": 0.5} and state["n"] == 2


# --- the fake ---------------------------------------------------------------------------------


async def test_scripted_matches_by_purpose_and_streams_in_pieces() -> None:
    s = Scripted({"LABEL": "p1.1|R\nEND|1\n", "STATE": lambda r: "echo " + r.task.splitlines()[1]}, chunk=5)
    pieces: list[str] = []
    r = await s.complete(Request("sys", "doc", "TASK LABEL3\nids"), pieces.append)
    assert r.text == "".join(pieces) == "p1.1|R\nEND|1\n" and len(pieces) == 3 and not r.truncated
    assert (await s.complete(Request("sys", "doc", "TASK STATE1\np1.1"), lambda _t: None)).text == "echo p1.1"
    assert r.usage.cached_tokens == 0
    again = await s.complete(Request("sys", "doc", "TASK LABEL4\nids"), lambda _t: None)
    assert again.usage.cached_tokens > 0  # the second call over the same prefix reads the cache
    assert [x.task.split("\n")[0] for x in s.requests] == ["TASK LABEL3", "TASK STATE1", "TASK LABEL4"]


async def test_scripted_refuses_an_unscripted_call_and_raises_scripted_errors() -> None:
    with pytest.raises(AssertionError, match="no scripted reply for 'CHECK'"):
        await Scripted({"LABEL": "x"}).complete(Request("s", "d", "TASK CHECK\n"), lambda _t: None)
    with pytest.raises(RateLimited):
        await Scripted(default=RateLimited()).complete(REQ, lambda _t: None)
    cut = await Scripted(default="abcdefghij", truncate_at=4).complete(REQ, lambda _t: None)
    assert (cut.text, cut.truncated) == ("abcd", True)


SPEC = {"type": "function", "function": {"name": "search", "parameters": {}}}


async def test_scripted_plays_chat_turns_completions_and_decisions() -> None:
    s = Scripted(chat_turns=[["Hello ", ToolCall("c1", "search", "{}")], ["Bye"]], completions=["first", "second"], chosen="revise")
    first = [e async for e in s.stream([{"role": "user", "content": "q"}], [SPEC], cache_key="k")]
    second = [e async for e in s.stream([], [], effort="low")]
    assert first == ["Hello ", ToolCall("c1", "search", "{}")] and second == ["Bye"]
    assert [c.cache_key for c in s.chat_calls] == ["k", None] and s.chat_calls[1].effort == "low"
    assert [await s.ask("a", "b"), await s.ask("c", "d")] == ["first", "second"] and s.asked[1] == ("c", "d")
    got = await s.choice(["x"], "pick", {"approve": "yes", "revise": "change"})
    assert got.choice == "revise" and s.decisions[0].choices == ("approve", "revise")
    assert (await s.predicates(["n"], {"q0": "?"})).probabilities == {"q0": 0.9}


@pytest.mark.parametrize("off", [{"allow_tools": False}, {"effort": "low"}, {"tools": []}])
async def test_scripted_refuses_a_tool_call_on_a_call_with_the_tools_off(off) -> None:
    def script() -> Scripted:
        return Scripted(chat_turns=[[ToolCall("c1", "search", "{}")]])

    args = {"tools": [SPEC], "allow_tools": True, "effort": None} | off
    with pytest.raises(AssertionError, match="tools off"):
        [e async for e in script().stream([], args["tools"], allow_tools=args["allow_tools"], effort=args["effort"])]
    on = [e async for e in script().stream([], [SPEC])]
    assert on == [ToolCall("c1", "search", "{}")]


def test_importing_the_model_layer_loads_no_sdk() -> None:
    import subprocess

    code = "import sys, fact_extractor.llm\nbad = [m for m in ('openai', 'langchain_openai', 'langchain_core') if m in sys.modules]\nassert not bad, bad\n"
    subprocess.run([sys.executable, "-c", code], check=True, capture_output=True)


async def test_the_chat_request_keeps_the_tools_unless_refused_or_empty_and_asks_for_usage_with_the_cached_count() -> None:
    tools = [{"type": "function", "function": {"name": "search", "parameters": {}}}]
    messages = [{"role": "user", "content": "q"}]

    async def run(tool_list: list[dict[str, object]], **kw: object) -> tuple[dict[str, object], list[object]]:
        seen: dict[str, object] = {}
        usage = SimpleNamespace(prompt_tokens=500, completion_tokens=7, prompt_tokens_details=SimpleNamespace(cached_tokens=400))
        chat = OpenAIChat("m", api_key="not-a-key")
        chat._client = _fake_sdk([_delta("hi"), SimpleNamespace(choices=[], usage=usage)], seen)  # type: ignore[assignment]
        return seen, [e async for e in chat.stream(messages, tool_list, **kw)]  # type: ignore[arg-type]

    refused, _ = await run(tools, allow_tools=False)
    assert refused["tools"] == tools and refused["tool_choice"] == "none"
    default, events = await run(tools)
    assert default["tools"] == tools and default["tool_choice"] is openai.omit
    empty, _ = await run([], allow_tools=False)
    assert empty["tools"] is openai.omit and empty["tool_choice"] is openai.omit
    assert default["stream_options"] == {"include_usage": True}
    assert events[0] == "hi" and events[-1] == ChatUsage(500, 400, 7, "m")  # the usage comes out last


# --- embeddings and pictures ------------------------------------------------------------


def _embed_sdk(seen):
    class Embeddings:
        async def create(self, **kw):
            seen.append(kw)
            # answers out of order, vector = [index, len(text)]
            data = [SimpleNamespace(index=i, embedding=[float(i), float(len(t))]) for i, t in enumerate(kw["input"])]
            return SimpleNamespace(data=list(reversed(data)))
    return SimpleNamespace(embeddings=Embeddings())


async def test_the_embedder_batches_guards_blank_texts_and_keeps_the_order_of_the_texts(monkeypatch):
    monkeypatch.setattr(E, "EMBED_BATCH", 2)
    seen = []
    e = OpenAIEmbedder("m", dimensions=8, api_key="not-a-key")
    e._client = _embed_sdk(seen)
    assert await e.embed(["a", "", "ccc"]) == [[0.0, 1.0], [1.0, 1.0], [0.0, 3.0]]
    assert [s["input"] for s in seen] == [["a", " "], ["ccc"]]
    assert all(s["model"] == "m" and s["dimensions"] == 8 for s in seen)
    assert await e.embed([]) == [] and len(seen) == 2


def _picture_sdk(seen, reply):
    class Completions:
        async def create(self, **kw):
            seen.update(kw)
            if isinstance(reply, Exception):
                raise reply
            return reply
    return SimpleNamespace(chat=SimpleNamespace(completions=Completions()))

CALL = PictureCall(b"\x89PNG", "image/png", "SYS", "TASK", {"type": "object"}, effort="low", purpose="PICTURE p1")


def test_a_picture_goes_as_a_base64_data_url():
    assert data_url(CALL) == "data:image/png;base64," + base64.b64encode(b"\x89PNG").decode()


async def test_a_picture_is_sent_with_its_task_and_schema_and_the_answer_and_tokens_are_read():
    seen = {}
    usage = SimpleNamespace(prompt_tokens=900, completion_tokens=40, prompt_tokens_details=SimpleNamespace(cached_tokens=0))
    reply = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{"a":1}'))], usage=usage)
    p = OpenAIPicture("m", api_key="not-a-key")
    p._client = _picture_sdk(seen, reply)
    text, used = await p.read(CALL)
    assert text == '{"a":1}' and (used.input_tokens, used.output_tokens) == (900, 40)
    sys_msg, user = seen["messages"]
    assert sys_msg == {"role": "system", "content": "SYS"}
    assert user["content"] == [{"type": "text", "text": "TASK"},
                               {"type": "image_url", "image_url": {"url": data_url(CALL), "detail": "high"}}]
    assert seen["response_format"]["json_schema"] == {"name": "reading", "schema": {"type": "object"}, "strict": True}
    assert seen["reasoning_effort"] == "low"
    [entry] = p.log.entries
    assert entry.purpose == "PICTURE p1" and entry.usage.input_tokens == 900


async def test_a_picture_without_usage_or_content_reads_as_empty():
    p = OpenAIPicture("m", api_key="not-a-key")
    p._client = _picture_sdk({}, SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=None))], usage=None))
    text, used = await p.read(CALL)
    assert text == "" and used.input_tokens == 0


async def test_a_picture_maps_sdk_errors_to_ours_and_logs_the_failure():
    request = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    limited = openai.RateLimitError("slow down", response=httpx.Response(429, request=request), body=None)
    broken = openai.APIConnectionError(request=request)
    for error, want in ((limited, RateLimited), (broken, CallFailed), (TimeoutError("late"), CallFailed)):
        p = OpenAIPicture("m", api_key="not-a-key")
        p._client = _picture_sdk({}, error)
        with pytest.raises(want):
            await p.read(CALL)
        assert p.log.entries[0].error


@pytest.mark.parametrize("cls", [OpenAIClient, OpenAICompletion, OpenAIPicture, OpenAIChat, OpenAIEmbedder, OpenAIDecisionsClient,
                                 AnthropicClient, AnthropicCompletion, AnthropicPicture, AnthropicChat])
def test_no_model_client_reads_the_environment_for_its_model(cls: type) -> None:
    assert inspect.signature(cls).parameters["model"].default is inspect.Parameter.empty


def _failing_sdk(error: Exception) -> SimpleNamespace:
    async def create(**_kw: object) -> None:
        raise error

    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)), embeddings=SimpleNamespace(create=create))


async def _complete(sdk: SimpleNamespace) -> None:
    c = OpenAICompletion("m", api_key="not-a-key")
    c._client = sdk  # type: ignore[assignment]
    await c.ask("s", "u")


async def _chat(sdk: SimpleNamespace) -> None:
    c = OpenAIChat("m", api_key="not-a-key")
    c._client = sdk  # type: ignore[assignment]
    _ = [e async for e in c.stream([], [])]


async def _embed(sdk: SimpleNamespace) -> None:
    e = OpenAIEmbedder("m", api_key="not-a-key")
    e._client = sdk  # type: ignore[assignment]
    await e.embed(["a"])


@pytest.mark.parametrize("call", [_complete, _chat, _embed])
@pytest.mark.parametrize("kind", ["rate limit", "connection"])
async def test_every_openai_client_maps_sdk_errors_to_ours(call: Callable[[SimpleNamespace], object], kind: str) -> None:
    request = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    error = (openai.RateLimitError("slow down", response=httpx.Response(429, request=request), body=None)
             if kind == "rate limit" else openai.APIConnectionError(request=request))
    with pytest.raises(RateLimited if kind == "rate limit" else CallFailed) as raised:
        await call(_failing_sdk(error))  # type: ignore[misc]
    assert type(raised.value) is (RateLimited if kind == "rate limit" else CallFailed)


def test_usage_of_counts_cached_tokens_as_zero_when_the_api_gives_no_details() -> None:
    from fact_extractor.llm.openai_common import usage_of

    assert usage_of(SimpleNamespace(prompt_tokens=5, completion_tokens=2, prompt_tokens_details=None)) == Usage(5, 0, 2)  # type: ignore[arg-type]
    assert usage_of(None) == Usage()
