"""The chat model: one streamed turn with tools. Yields text pieces as they arrive, then each complete tool
call, then the call's token counts."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, TypeAlias

from ..settings import Settings
from .errors import ModelUnavailable
from .openai_client import effort_param
from .openai_common import failure, usage_of

if TYPE_CHECKING:  # the SDK is imported when a client is built, so importing fact_extractor.llm stays light
    import openai
    from openai import AsyncStream
    from openai.types.chat import ChatCompletionChunk, ChatCompletionMessageParam, ChatCompletionToolParam
    from openai.types.chat.chat_completion_chunk import ChoiceDeltaToolCall

# the SDK's own parameter types: messages and tools are built in typed code, so no cast is needed to send them
ChatMessage: TypeAlias = "ChatCompletionMessageParam"
ToolSpec: TypeAlias = "ChatCompletionToolParam"

CHAT_EFFORT = "none"  # reasoning effort of a turn that may call tools
CHAT_MAX_TOKENS = 8000
COMPOSE_MAX_TOKENS = 12000  # the compose call: reasoning counts against the completion limit
# A tool call's arguments longer than this are a runaway, not a call: the longest real one logged was about 1,100 characters,
# and one live call (2026-12-02) wrote 47,000 characters of whitespace until the token limit, for 38 seconds.
MAX_TOOL_ARGUMENTS = 16_000


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: str  # the JSON text the model wrote


@dataclass(frozen=True)
class ChatUsage:
    """The last item of a stream, when the API reported token usage."""

    input_tokens: int | None = None
    cached_tokens: int | None = None
    output_tokens: int | None = None
    model: str = ""
    cache_write_tokens: int | None = None  # input tokens written to the prompt cache (counted in input_tokens)


ChatEvent = str | ToolCall | ChatUsage


class ChatClient(Protocol):
    def stream(
        self, messages: Sequence[ChatMessage], tools: Sequence[ToolSpec], *,
        cache_key: str | None = None, allow_tools: bool = True, effort: str | None = None,
    ) -> AsyncIterator[ChatEvent]:
        """One model turn. `cache_key` routes every turn of one run to the same prompt cache. With
        `allow_tools=False` the tool list is still sent, with tool_choice none, so the request starts the
        same and stays cached. With an `effort` the call is the compose step: it gets no tools at all."""
        ...


def require_key(api_key: str | None) -> None:
    """Raise ModelUnavailable before an OpenAI client is built, so a missing key is a clear message. Every client that calls
    this is OpenAI's (chat, completions, pictures, Decisions, embeddings): it checks OPENAI_API_KEY."""
    if not (api_key or Settings.load().has_openai_key):
        raise ModelUnavailable("OPENAI_API_KEY is not set")


class _ToolCalls:
    """Tool-call deltas arrive in pieces, keyed by index; this puts them together."""

    def __init__(self) -> None:
        self._parts: dict[int, tuple[str, str, str]] = {}

    def collect(self, deltas: Sequence[ChoiceDeltaToolCall]) -> None:
        for tc in deltas:
            cur = self._parts.get(tc.index, ("", "", ""))
            name = tc.function.name if tc.function else None
            arguments = tc.function.arguments if tc.function else None
            self._parts[tc.index] = (tc.id or cur[0], cur[1] + (name or ""), cur[2] + (arguments or ""))

    def runaway(self) -> bool:
        """A call's arguments have grown past any real call's."""
        return any(len(a) > MAX_TOOL_ARGUMENTS for _, _, a in self._parts.values())

    def done(self) -> list[ToolCall]:
        return [ToolCall(i or f"call_{uuid.uuid4().hex[:8]}", n, a) for i, n, a in (self._parts[k] for k in sorted(self._parts))]


def _usage_of(chunk: ChatCompletionChunk, model: str) -> ChatUsage | None:
    u = usage_of(chunk.usage)
    return ChatUsage(u.input_tokens, u.cached_tokens, u.output_tokens, model) if chunk.usage else None


class _Read:
    """One streamed model call: the text as it arrives (`play`), then its tool calls and usage. A runaway call is cut."""

    def __init__(self, model: str) -> None:
        self.model = model
        self.calls = _ToolCalls()
        self.usage: ChatUsage | None = None
        self.said = False

    async def play(self, stream: AsyncStream[ChatCompletionChunk]) -> AsyncIterator[str]:
        async for chunk in stream:
            self.usage = _usage_of(chunk, self.model) or self.usage  # the last chunk, with no choices
            for choice in chunk.choices:
                if choice.delta.content:
                    self.said = True
                    yield choice.delta.content
                self.calls.collect(choice.delta.tool_calls or [])
            if self.calls.runaway():
                await stream.close()
                return


class OpenAIChat:
    """Chat Completions with tools and stream=True, built on first use. The SDK does not retry."""

    def __init__(self, model: str, timeout: float = 120.0, *, api_key: str | None = None) -> None:
        self.model = model
        self.timeout = timeout
        self._api_key = api_key
        self._client: openai.AsyncOpenAI | None = None

    def _sdk(self) -> openai.AsyncOpenAI:
        if self._client is None:
            import openai

            require_key(self._api_key)
            self._client = openai.AsyncOpenAI(api_key=self._api_key, timeout=self.timeout, max_retries=0)
        return self._client

    async def _open(
        self, messages: Sequence[ChatMessage], tools: Sequence[ToolSpec], *,
        cache_key: str | None, allow_tools: bool, effort: str | None,
    ) -> AsyncStream[ChatCompletionChunk]:
        import openai

        # the API rejects an empty tools list; a call with an effort is the compose call and sends no tools
        send_tools = bool(tools) and effort is None
        return await self._sdk().chat.completions.create(
            model=self.model, messages=list(messages), reasoning_effort=effort_param(effort or CHAT_EFFORT),
            max_completion_tokens=COMPOSE_MAX_TOKENS if effort else CHAT_MAX_TOKENS,
            stream=True, stream_options={"include_usage": True},
            tools=list(tools) if send_tools else openai.omit,
            tool_choice="none" if send_tools and not allow_tools else openai.omit,
            prompt_cache_key=cache_key or openai.omit,
        )

    async def stream(
        self, messages: Sequence[ChatMessage], tools: Sequence[ToolSpec], *,
        cache_key: str | None = None, allow_tools: bool = True, effort: str | None = None,
    ) -> AsyncIterator[ChatEvent]:
        """A runaway tool call (MAX_TOOL_ARGUMENTS) is cut where it is seen and the call is made again once, when no text
        was given yet; a second runaway is given as it was cut, and the tool run reports its arguments as not JSON. The
        tokens of a cut call are not reported: the API counts them only at the end of the stream."""
        import openai

        for attempt in (1, 2):
            read = _Read(self.model)
            try:
                async for piece in read.play(await self._open(messages, tools, cache_key=cache_key, allow_tools=allow_tools, effort=effort)):
                    yield piece
            except (openai.APIError, TimeoutError) as e:
                raise failure(e) from e
            if not read.calls.runaway() or read.said or attempt == 2:
                break
        calls, usage = read.calls, read.usage
        for call in calls.done():
            yield call
        if usage is not None:
            yield usage
