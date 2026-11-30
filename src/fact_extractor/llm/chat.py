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
    """Raise ModelUnavailable before a client is built, so a missing key is a clear message."""
    if not (api_key or Settings.load().has_api_key):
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

    def done(self) -> list[ToolCall]:
        return [ToolCall(i or f"call_{uuid.uuid4().hex[:8]}", n, a) for i, n, a in (self._parts[k] for k in sorted(self._parts))]


def _usage_of(chunk: ChatCompletionChunk, model: str) -> ChatUsage | None:
    if not chunk.usage:
        return None
    details = chunk.usage.prompt_tokens_details
    return ChatUsage(chunk.usage.prompt_tokens, details.cached_tokens if details else None,
                     chunk.usage.completion_tokens, model)


class OpenAIChat:
    """Chat Completions with tools and stream=True, built on first use. The SDK does not retry."""

    def __init__(self, model: str | None = None, timeout: float = 120.0, *, api_key: str | None = None) -> None:
        self.model = model or Settings.load().model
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
        stream = await self._open(messages, tools, cache_key=cache_key, allow_tools=allow_tools, effort=effort)
        calls = _ToolCalls()
        usage: ChatUsage | None = None
        async for chunk in stream:
            usage = _usage_of(chunk, self.model) or usage  # the last chunk, with no choices
            for choice in chunk.choices:
                if choice.delta.content:
                    yield choice.delta.content
                calls.collect(choice.delta.tool_calls or [])
        for call in calls.done():
            yield call
        if usage is not None:
            yield usage
