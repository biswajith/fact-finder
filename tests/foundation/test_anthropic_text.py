"""llm/anthropic_text.py: the Anthropic extraction, completion and picture clients, tested with fakes only.

The SDK is real; its HTTP transport is an httpx MockTransport, so the request body each client sends is what is pinned."""

from __future__ import annotations

import asyncio
import base64
import json
from collections.abc import Callable

import anthropic
import httpx2 as httpx
import pytest

from fact_extractor.domain.usage import Usage
from fact_extractor.llm import CallFailed, CallLog, ModelUnavailable, RateLimited, Request
from fact_extractor.llm.anthropic_text import AnthropicClient, AnthropicCompletion, AnthropicPicture
from fact_extractor.llm.picture import PictureCall

SCHEMA: dict[str, object] = {"type": "object", "properties": {"a": {"type": "string"}}, "required": ["a"],
                             "additionalProperties": False}
USAGE = {"input_tokens": 10, "cache_read_input_tokens": 100, "cache_creation_input_tokens": 5, "output_tokens": 7}


def _message(blocks: list[dict[str, object]], stop: str = "end_turn", details: dict[str, object] | None = None) -> dict[str, object]:
    return {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-haiku-5-5", "content": blocks,
            "stop_reason": stop, "stop_details": details, "stop_sequence": None, "usage": USAGE}


def _sse(message: dict[str, object]) -> bytes:
    """The server-sent events of a streamed answer holding `message`'s blocks."""
    def ev(name: str, data: dict[str, object]) -> str:
        return f"event: {name}\ndata: {json.dumps(data)}\n\n"

    blocks = message["content"]
    assert isinstance(blocks, list)
    start = {**message, "content": [], "stop_reason": None}
    out = [ev("message_start", {"type": "message_start", "message": start})]
    for i, b in enumerate(blocks):
        if b["type"] == "thinking":
            out.append(ev("content_block_start", {"type": "content_block_start", "index": i,
                                                  "content_block": {"type": "thinking", "thinking": "", "signature": ""}}))
            out.append(ev("content_block_delta", {"type": "content_block_delta", "index": i,
                                                  "delta": {"type": "thinking_delta", "thinking": b["thinking"]}}))
        else:
            out.append(ev("content_block_start", {"type": "content_block_start", "index": i,
                                                  "content_block": {"type": "text", "text": ""}}))
            for piece in b["pieces"] if "pieces" in b else [b["text"]]:  # type: ignore[attr-defined]
                out.append(ev("content_block_delta", {"type": "content_block_delta", "index": i,
                                                      "delta": {"type": "text_delta", "text": piece}}))
        out.append(ev("content_block_stop", {"type": "content_block_stop", "index": i}))
    out.append(ev("message_delta", {"type": "message_delta", "delta": {"stop_reason": message["stop_reason"],
                                                                       "stop_details": message["stop_details"],
                                                                       "stop_sequence": None}, "usage": USAGE}))
    out.append(ev("message_stop", {"type": "message_stop"}))
    return "".join(out).encode()


REAL_SDK = anthropic.AsyncAnthropic  # before any test patches it


class Wire:
    """Stands in for the API: records the bodies sent and answers with `reply`."""

    def __init__(self, reply: dict[str, object] | None = None, *, status: int = 200, stream: bool = False) -> None:
        self.bodies: list[dict[str, object]] = []
        self.reply, self.status, self.stream = reply, status, stream

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.bodies.append(json.loads(request.content))
        if self.status != 200:
            kind = "rate_limit_error" if self.status == 429 else "api_error"
            return httpx.Response(self.status, json={"type": "error", "error": {"type": kind, "message": "boom"}})
        assert self.reply is not None
        if self.stream:
            return httpx.Response(200, content=_sse(self.reply), headers={"content-type": "text/event-stream"})
        return httpx.Response(200, json=self.reply)


@pytest.fixture
def wire(monkeypatch: pytest.MonkeyPatch) -> Callable[..., Wire]:
    def install(reply: dict[str, object] | None = None, *, status: int = 200, stream: bool = False) -> Wire:
        w = Wire(reply, status=status, stream=stream)

        def build(**kw: object) -> anthropic.AsyncAnthropic:
            return REAL_SDK(**kw, http_client=httpx.AsyncClient(transport=httpx.MockTransport(w.handle)))  # type: ignore[arg-type]

        monkeypatch.setattr(anthropic, "AsyncAnthropic", build)
        return w

    return install


def _text(*pieces: str) -> dict[str, object]:
    return {"type": "text", "text": "".join(pieces), "pieces": list(pieces)}


def _req(**kw: object) -> Request:
    return Request(**{"system": "SYSTEM", "document": "DOC", "task": "TASK LABEL3", "effort": "low",  # type: ignore[arg-type]
                      "max_output_tokens": 100, "cache_key": "k", **kw})


def _complete(client: AnthropicClient, request: Request) -> tuple[str, list[str], object]:
    seen: list[str] = []
    r = asyncio.run(client.complete(request, seen.append))
    return r.text, seen, r


# --- extraction -------------------------------------------------------------------------------


def test_extraction_body_caches_system_and_document_not_the_task(wire: Callable[..., Wire]) -> None:
    w = wire(_message([_text("hi")]), stream=True)
    asyncio.run(AnthropicClient("claude-haiku-5-5", api_key="x").complete(_req(), lambda _t: None))
    body = w.bodies[0]
    assert body["system"] == [{"type": "text", "text": "SYSTEM", "cache_control": {"type": "ephemeral"}}]
    assert body["messages"] == [{"role": "user", "content": [
        {"type": "text", "text": "DOC", "cache_control": {"type": "ephemeral"}},
        {"type": "text", "text": "TASK LABEL3"}]}]
    assert body["stream"] is True and body["model"] == "claude-haiku-5-5"
    assert body["thinking"] == {"type": "adaptive"}
    assert body["output_config"] == {"effort": "low"}
    assert body["max_tokens"] == 100 + 8000
    assert "cache_key" not in json.dumps(body) and "prompt_cache_key" not in body


def test_extraction_without_a_document_sends_the_task_alone(wire: Callable[..., Wire]) -> None:
    w = wire(_message([_text("hi")]), stream=True)  # a call about the facts (extract/calls.py): the API refuses an empty block
    asyncio.run(AnthropicClient("claude-haiku-5-5", api_key="x").complete(_req(document=""), lambda _t: None))
    assert w.bodies[0]["messages"] == [{"role": "user", "content": [{"type": "text", "text": "TASK LABEL3"}]}]


def test_extraction_effort_none_turns_thinking_off_and_adds_no_headroom(wire: Callable[..., Wire]) -> None:
    w = wire(_message([_text("hi")]), stream=True)
    asyncio.run(AnthropicClient("claude-haiku-5-5", api_key="x").complete(_req(effort="none"), lambda _t: None))
    body = w.bodies[0]
    assert body["thinking"] == {"type": "disabled"}
    assert body["output_config"] == {"effort": "low"}
    assert body["max_tokens"] == 100


def test_extraction_format_only_with_a_schema(wire: Callable[..., Wire]) -> None:
    w = wire(_message([_text('{"a":"b"}')]), stream=True)
    client = AnthropicClient("claude-haiku-5-5", api_key="x")
    asyncio.run(client.complete(_req(schema=SCHEMA), lambda _t: None))
    asyncio.run(client.complete(_req(), lambda _t: None))
    assert w.bodies[0]["output_config"] == {"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}}
    assert "format" not in w.bodies[1]["output_config"]  # type: ignore[operator]


def test_extraction_streams_text_only_and_reads_blocks_by_type(wire: Callable[..., Wire]) -> None:
    wire(_message([{"type": "thinking", "thinking": "hmm"}, _text("Hel", "lo")]), stream=True)
    text, seen, r = _complete(AnthropicClient("claude-haiku-5-5", api_key="x"), _req())
    assert text == "Hello" and seen == ["Hel", "lo"]
    assert r.truncated is False  # type: ignore[attr-defined]
    assert r.usage == Usage(input_tokens=115, cached_tokens=100, output_tokens=7, cache_write_tokens=5)  # type: ignore[attr-defined]


def test_extraction_truncated_on_max_tokens(wire: Callable[..., Wire]) -> None:
    wire(_message([_text("cut")], stop="max_tokens"), stream=True)
    _text_, _seen, r = _complete(AnthropicClient("claude-haiku-5-5", api_key="x"), _req())
    assert r.truncated is True  # type: ignore[attr-defined]


def test_extraction_refusal_is_a_failure_with_its_category(wire: Callable[..., Wire]) -> None:
    wire(_message([_text("")], stop="refusal", details={"type": "refusal", "category": "cyber", "explanation": "no"}), stream=True)
    with pytest.raises(CallFailed, match="refused: cyber no"):
        asyncio.run(AnthropicClient("claude-haiku-5-5", api_key="x").complete(_req(), lambda _t: None))


def test_extraction_429_is_rate_limited_and_500_is_call_failed(wire: Callable[..., Wire]) -> None:
    wire(status=429)
    with pytest.raises(RateLimited):
        asyncio.run(AnthropicClient("claude-haiku-5-5", api_key="x").complete(_req(), lambda _t: None))
    wire(status=500)
    with pytest.raises(CallFailed):
        asyncio.run(AnthropicClient("claude-haiku-5-5", api_key="x").complete(_req(), lambda _t: None))


# --- completion -------------------------------------------------------------------------------


def test_completion_body_and_log(wire: Callable[..., Wire]) -> None:
    w = wire(_message([{"type": "thinking", "thinking": "hmm"}, {"type": "text", "text": "answer"}]))
    log = CallLog()
    out = asyncio.run(AnthropicCompletion("claude-haiku-5-5", api_key="x", log=log).ask("SYS", "USER", "SUMMARY"))
    assert out == "answer"
    body = w.bodies[0]
    assert body["system"] == [{"type": "text", "text": "SYS", "cache_control": {"type": "ephemeral"}}]
    assert body["messages"] == [{"role": "user", "content": "USER"}]
    assert body["thinking"] == {"type": "adaptive"} and body["output_config"] == {"effort": "low"}
    assert body["max_tokens"] == 8000 + 8000 and "stream" not in body
    [entry] = log.entries
    assert (entry.purpose, entry.model, entry.error) == ("SUMMARY", "claude-haiku-5-5", "")
    assert entry.usage == Usage(input_tokens=115, cached_tokens=100, output_tokens=7, cache_write_tokens=5)


def test_completion_effort_none_and_default_purpose(wire: Callable[..., Wire]) -> None:
    w = wire(_message([_text("ok")]))
    log = CallLog()
    asyncio.run(AnthropicCompletion("claude-haiku-5-5", api_key="x", log=log).ask("S", "U", effort="none"))
    assert w.bodies[0]["thinking"] == {"type": "disabled"} and w.bodies[0]["max_tokens"] == 8000
    assert log.entries[0].purpose == "completion"


def test_completion_sends_the_given_answer_cap_with_its_headroom(wire: Callable[..., Wire]) -> None:
    w = wire(_message([_text("ok")]))
    asyncio.run(AnthropicCompletion("claude-haiku-5-5", api_key="x", log=CallLog()).ask("S", "U", effort="none", max_tokens=20000))
    assert w.bodies[0]["max_tokens"] == 20000
    asyncio.run(AnthropicCompletion("claude-haiku-5-5", api_key="x", log=CallLog()).ask("S", "U"))
    assert w.bodies[1]["max_tokens"] == 8000 + 8000


def test_completion_errors_are_mapped_and_logged(wire: Callable[..., Wire]) -> None:
    log = CallLog()
    wire(status=429)
    with pytest.raises(RateLimited):
        asyncio.run(AnthropicCompletion("claude-haiku-5-5", api_key="x", log=log).ask("S", "U", "P"))
    wire(_message([_text("")], stop="refusal"))
    with pytest.raises(CallFailed, match="refused"):
        asyncio.run(AnthropicCompletion("claude-haiku-5-5", api_key="x", log=log).ask("S", "U", "P"))
    assert [e.error.split(":")[0] for e in log.entries] == ["RateLimited", "CallFailed"]
    assert all(e.usage == Usage() for e in log.entries)


def test_missing_key_is_model_unavailable_and_logged(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr("fact_extractor.llm.anthropic_common.Settings.load", lambda: type("S", (), {"has_anthropic_key": False})())
    log = CallLog()
    with pytest.raises(ModelUnavailable, match="ANTHROPIC_API_KEY"):
        asyncio.run(AnthropicCompletion("claude-haiku-5-5", log=log).ask("S", "U", "P"))
    picture = AnthropicPicture("claude-haiku-5-5", log=log)
    with pytest.raises(ModelUnavailable, match="ANTHROPIC_API_KEY"):
        asyncio.run(picture.read(PictureCall(b"x", "image/png", "S", "T", SCHEMA)))
    assert [e.error.split(":")[0] for e in log.entries] == ["ModelUnavailable", "ModelUnavailable"]


# --- picture ----------------------------------------------------------------------------------


def test_picture_body_image_first_then_task_with_schema(wire: Callable[..., Wire]) -> None:
    w = wire(_message([_text('{"a":"b"}')]))
    log = CallLog()
    call = PictureCall(b"\x89PNG", "image/png", "SYS", "TASK", SCHEMA, "medium", "PICTURE")
    text, usage = asyncio.run(AnthropicPicture("claude-haiku-5-5", api_key="x", log=log).read(call))
    assert text == '{"a":"b"}' and usage.input_tokens == 115
    body = w.bodies[0]
    assert body["system"] == [{"type": "text", "text": "SYS", "cache_control": {"type": "ephemeral"}}]
    assert body["messages"] == [{"role": "user", "content": [
        {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": base64.b64encode(b"\x89PNG").decode()}},
        {"type": "text", "text": "TASK"}]}]
    assert body["output_config"] == {"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}}
    assert body["thinking"] == {"type": "adaptive"} and body["max_tokens"] == 6000 + 8000
    assert log.entries[0].purpose == "PICTURE"


def test_picture_errors_and_unknown_type_are_call_failed(wire: Callable[..., Wire]) -> None:
    log = CallLog()
    wire(status=500)
    with pytest.raises(CallFailed):
        asyncio.run(AnthropicPicture("claude-haiku-5-5", api_key="x", log=log).read(PictureCall(b"x", "image/png", "S", "T", SCHEMA)))
    with pytest.raises(CallFailed, match="not one Anthropic reads"):
        asyncio.run(AnthropicPicture("claude-haiku-5-5", api_key="x", log=log).read(PictureCall(b"x", "image/bmp", "S", "T", SCHEMA)))
    assert len(log.entries) == 2 and all(e.error for e in log.entries)
