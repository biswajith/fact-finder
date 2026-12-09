"""The chat model on Anthropic: the same streamed turn as `OpenAIChat`, from the same OpenAI-shaped messages and tool specs.

The rest of the app builds OpenAI-shaped messages; `convert` turns them into a Messages API request. Caching on Anthropic is a
prefix match (tools, then system, then messages), so the conversion is deterministic: the same messages give the same bytes,
and a turn that adds messages at the end leaves every earlier byte as it was. A reordered key or a rewritten earlier message
would miss the cache on every later call, which is the cost of the chat.

- The leading `system` messages become the top-level `system`, as text blocks; the cache marker is on the last of them, so
  one marker caches the tools and the system prompt together. The top-level `cache_control` caches the growing conversation.
- A later `system` message becomes a mid-conversation `role: system` message when the API allows one there: after a user message
  (or tool results, which are one) and before an assistant message or at the end. Where it does not hold (after an assistant
  message, or before a user message) the text goes into a user message as a text block instead.
- The tool loop runs at effort `none`: thinking is off, so no thinking blocks have to go back with the tool results. The
  compose call (an effort, no tools) thinks; its thinking is not replayed, the app keeps only its text.
- `cache_key` is accepted and not sent: it has no Anthropic meaning (the cache is a prefix match).
- Errors are not mapped, as in `OpenAIChat`: the SDK's errors reach the caller, and the chat does not retry. Only a refusal
  (`stop_reason` refusal) is raised here, as `CallFailed`.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

from .anthropic_common import cache_marker, effort_param, failure, max_tokens, require_key, thinking_param, usage_of
from .chat import CHAT_EFFORT, CHAT_MAX_TOKENS, COMPOSE_MAX_TOKENS, MAX_TOOL_ARGUMENTS, ChatEvent, ChatMessage, ChatUsage, ToolCall, ToolSpec
from .errors import CallFailed

if TYPE_CHECKING:  # the SDK is imported when a client is built, so importing fact_extractor.llm stays light
    import anthropic
    from anthropic.lib.streaming import AsyncMessageStream, AsyncMessageStreamManager, ParsedMessageStreamEvent
    from openai.types.chat import ChatCompletionAssistantMessageParam
    from anthropic.types import ContentBlockParam, MessageParam, TextBlockParam, ToolParam, ToolResultBlockParam


@dataclass
class _Entry:
    role: Literal["user", "assistant", "system"]
    blocks: list[ContentBlockParam] = field(default_factory=list)
    text: str = ""  # a system entry's text


def _text_of(content: object) -> str:
    """The text of a message's content: a string, or a list of text parts."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, Sequence):
        parts: list[str] = []
        for part in content:
            if not isinstance(part, dict) or part.get("type") not in ("text", "refusal"):
                raise ValueError(f"the chat sends text only; got a {part.get('type') if isinstance(part, dict) else type(part).__name__} part")
            parts.append(str(part.get("text") or part.get("refusal") or ""))
        return "".join(parts)
    raise ValueError(f"cannot read message content of type {type(content).__name__}")


def _text_block(text: str) -> TextBlockParam:
    return {"type": "text", "text": text}


def _input_of(arguments: str) -> dict[str, object]:
    """The `input` of a tool_use block: the JSON the model wrote. Text that is not a JSON object goes back as {"raw": text};
    the tool run refuses such a call (`parsed_args`), and the model reads the refusal."""
    try:
        parsed: object = json.loads(arguments or "{}")
    except ValueError:
        return {"raw": arguments}
    return parsed if isinstance(parsed, dict) else {"raw": arguments}


def _assistant_entry(m: ChatCompletionAssistantMessageParam) -> _Entry | None:
    blocks: list[ContentBlockParam] = []
    text = _text_of(m.get("content"))
    if text.strip():  # the API rejects an empty text block
        blocks.append(_text_block(text))
    for call in m.get("tool_calls") or []:
        if call["type"] != "function":
            raise ValueError(f"unsupported tool call type {call['type']!r}")
        blocks.append({"type": "tool_use", "id": call["id"], "name": call["function"]["name"],
                       "input": _input_of(call["function"]["arguments"])})
    return _Entry("assistant", blocks) if blocks else None


def _entry_of(m: ChatMessage) -> _Entry | None:
    if m["role"] == "system" or m["role"] == "developer":
        return _Entry("system", text=_text_of(m.get("content")))
    if m["role"] == "user":
        text = _text_of(m.get("content"))
        return _Entry("user", [_text_block(text)]) if text.strip() else None
    if m["role"] == "tool":
        result: ToolResultBlockParam = {"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": _text_of(m.get("content"))}
        return _Entry("user", [result])
    if m["role"] == "assistant":
        return _assistant_entry(m)
    raise ValueError(f"unsupported message role {m['role']!r}")


def _entries(messages: Sequence[ChatMessage]) -> list[_Entry]:
    return [e for e in (_entry_of(m) for m in messages) if e is not None]


def _merged(entries: list[_Entry]) -> list[_Entry]:
    """Consecutive messages of one role are one message: the results of one assistant turn go back in ONE user message, and a
    run of system messages is one system message."""
    out: list[_Entry] = []
    for e in entries:
        if out and out[-1].role == e.role:
            out[-1].blocks.extend(e.blocks)
            out[-1].text = f"{out[-1].text}\n\n{e.text}" if e.role == "system" else ""
        else:
            out.append(_Entry(e.role, list(e.blocks), e.text))
    return out


def _tool_results_first(blocks: list[ContentBlockParam]) -> list[ContentBlockParam]:
    """In a user message the tool results come before any text (the API requires it)."""
    return [b for b in blocks if b["type"] == "tool_result"] + [b for b in blocks if b["type"] != "tool_result"]


def _system_of(messages: Sequence[ChatMessage]) -> list[TextBlockParam]:
    system: list[TextBlockParam] = [_text_block(_text_of(m.get("content"))) for m in messages]
    if system:
        system[-1]["cache_control"] = cache_marker()  # tools render before system: this one marker caches both
    return system


def _placed(entries: list[_Entry]) -> list[_Entry]:
    """A mid-conversation system message must follow a user message and be last or be followed by an assistant message; one
    that cannot is a text block of a user message."""
    for i, e in enumerate(entries):
        after_user = i > 0 and entries[i - 1].role == "user"
        before_assistant = i + 1 == len(entries) or entries[i + 1].role == "assistant"
        if e.role == "system" and not (after_user and before_assistant):
            e.role, e.blocks = "user", [_text_block(e.text)]
    return _merged(entries)


def _message_of(e: _Entry) -> MessageParam:
    if e.role == "system":
        return {"role": "system", "content": e.text}
    if e.role == "user":
        return {"role": "user", "content": _tool_results_first(e.blocks)}
    return {"role": "assistant", "content": e.blocks}


def _tool_of(spec: ToolSpec) -> ToolParam:
    fn = spec["function"]
    tool: ToolParam = {"name": fn["name"], "input_schema": dict(fn.get("parameters") or {})}
    if fn.get("description"):
        tool["description"] = fn["description"]  # the key order is fixed: name, input_schema, description
    return tool


def convert(messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]) -> tuple[list[TextBlockParam], list[MessageParam], list[ToolParam]]:
    """The `system`, `messages` and `tools` of a Messages API request, from the app's OpenAI-shaped messages and tool specs."""
    leading = 0
    while leading < len(messages) and messages[leading]["role"] in ("system", "developer"):
        leading += 1
    entries = _placed(_merged(_entries(messages[leading:])))
    return _system_of(messages[:leading]), [_message_of(e) for e in entries], [_tool_of(t) for t in tools]


class _Calls:
    """The tool_use blocks of one stream: id and name from the block start, the arguments from the JSON deltas."""

    def __init__(self) -> None:
        self._parts: dict[int, tuple[str, str, str]] = {}

    def start(self, index: int, call_id: str, name: str) -> None:
        self._parts[index] = (call_id, name, "")

    def add(self, index: int, partial_json: str) -> None:
        call_id, name, arguments = self._parts.get(index, ("", "", ""))
        self._parts[index] = (call_id, name, arguments + partial_json)

    def runaway(self) -> bool:
        """A call's arguments have grown past any real call's."""
        return any(len(a) > MAX_TOOL_ARGUMENTS for _, _, a in self._parts.values())

    def done(self) -> list[ToolCall]:
        return [ToolCall(i or f"call_{uuid.uuid4().hex[:8]}", n, a or "{}") for i, n, a in (self._parts[k] for k in sorted(self._parts))]


class _Read:
    """One streamed model call: the text as it arrives (`play`), then its tool calls and usage. A runaway call is cut."""

    def __init__(self, model: str) -> None:
        self.model = model
        self.calls = _Calls()
        self.usage: ChatUsage | None = None
        self.said = False

    def _on(self, event: ParsedMessageStreamEvent[None]) -> str | None:
        """Take one stream event; the text it carries, if any. Thinking deltas are never given."""
        if event.type == "content_block_start" and event.content_block.type == "tool_use":
            self.calls.start(event.index, event.content_block.id, event.content_block.name)
        elif event.type == "content_block_delta" and event.delta.type == "text_delta" and event.delta.text:
            self.said = True
            return event.delta.text
        elif event.type == "content_block_delta" and event.delta.type == "input_json_delta":
            self.calls.add(event.index, event.delta.partial_json)
        return None

    async def play(self, stream: AsyncMessageStream) -> AsyncIterator[str]:
        async for event in stream:
            piece = self._on(event)
            if piece is not None:
                yield piece
            if self.calls.runaway():
                return  # leaving the stream's context closes it
        await self._finish(stream)

    async def _finish(self, stream: AsyncMessageStream) -> None:
        final = await stream.get_final_message()
        if final.stop_reason == "refusal":
            category = final.stop_details.category if final.stop_details else None
            raise CallFailed(f"the model refused the request ({category or 'no category'})")
        u = usage_of(final.usage)
        self.usage = ChatUsage(input_tokens=u.input_tokens, cached_tokens=u.cached_tokens, output_tokens=u.output_tokens,
                               cache_write_tokens=u.cache_write_tokens, model=self.model)


class AnthropicChat:
    """Messages API with tools and streaming, built on first use. The SDK does not retry (`llm.retry` is the one policy)."""

    def __init__(self, model: str, timeout: float = 120.0, *, api_key: str | None = None) -> None:
        self.model = model
        self.timeout = timeout
        self._api_key = api_key
        self._client: anthropic.AsyncAnthropic | None = None

    def _sdk(self) -> anthropic.AsyncAnthropic:
        if self._client is None:
            import anthropic

            require_key(self._api_key)
            self._client = anthropic.AsyncAnthropic(api_key=self._api_key, timeout=self.timeout, max_retries=0)
        return self._client

    def _open(self, messages: Sequence[ChatMessage], tools: Sequence[ToolSpec], *, allow_tools: bool, effort: str | None) -> AsyncMessageStreamManager:
        import anthropic

        e = effort or CHAT_EFFORT
        system, converted, specs = convert(messages, tools)
        # the API rejects an empty tools list; a call with an effort is the compose call and sends no tools
        send_tools = bool(specs) and effort is None
        return self._sdk().messages.stream(
            model=self.model, max_tokens=max_tokens(COMPOSE_MAX_TOKENS if effort else CHAT_MAX_TOKENS, e),
            system=system or anthropic.omit, messages=converted, tools=specs if send_tools else anthropic.omit,
            tool_choice={"type": "none"} if send_tools and not allow_tools else anthropic.omit,
            thinking=thinking_param(e), output_config={"effort": effort_param(e)}, cache_control=cache_marker(),
        )

    async def stream(
        self, messages: Sequence[ChatMessage], tools: Sequence[ToolSpec], *,
        cache_key: str | None = None, allow_tools: bool = True, effort: str | None = None,
    ) -> AsyncIterator[ChatEvent]:
        """A runaway tool call (MAX_TOOL_ARGUMENTS) is cut where it is seen and the call is made again once, when no text
        was given yet; a second runaway is given as it was cut, and the tool run reports its arguments as not JSON. The
        tokens of a cut call are not reported. `cache_key` is not sent: the cache is a prefix match."""
        import anthropic

        for attempt in (1, 2):
            read = _Read(self.model)
            try:
                async with self._open(messages, tools, allow_tools=allow_tools, effort=effort) as stream:
                    async for piece in read.play(stream):
                        yield piece
            except (anthropic.APIError, TimeoutError) as e:
                raise failure(e) from e
            if not read.calls.runaway() or read.said or attempt == 2:
                break
        for call in read.calls.done():
            yield call
        if read.usage is not None:
            yield read.usage
