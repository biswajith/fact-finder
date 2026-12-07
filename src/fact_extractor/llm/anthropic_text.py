"""The Anthropic clients for the text calls: extraction (streamed), plain completions and picture reading.

They mirror OpenAIClient, OpenAICompletion and OpenAIPicture (same protocols, same errors, same call log). What is different
is caching: Anthropic caches only up to a `cache_control` marker, so the extraction call marks its system prompt and its
document and leaves the task unmarked. Every call on one document sends byte-identical system and document, so it reads them
from the cache (the pipeline's warm-up sends the first call alone, which writes the cache once).
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Literal

from ..domain.usage import Usage
from ..settings import Settings
from .anthropic_common import cache_marker, effort_param, failure, max_tokens, require_key, thinking_param, usage_of
from .calllog import CallLog
from .completion import COMPLETION_EFFORT, COMPLETION_MAX_TOKENS
from .errors import CallFailed
from .picture import PICTURE_MAX_TOKENS, PictureCall
from .types import Request, Response

if TYPE_CHECKING:  # the SDK is imported when a client is built, so importing fact_extractor.llm stays light
    import anthropic
    from anthropic.types import ContentBlock, ImageBlockParam, Message, OutputConfigParam, TextBlockParam


def _system(text: str) -> list[TextBlockParam]:
    return [{"type": "text", "text": text, "cache_control": cache_marker()}]


def _content(request: Request) -> list[TextBlockParam]:
    """The document, marked: shared by every call on it, so read from the cache; then the task, which differs per call. A
    call about the facts has no document (`extract/calls.py`), and the API refuses an empty text block, so it sends the task
    alone."""
    task: TextBlockParam = {"type": "text", "text": request.task}
    if not request.document:
        return [task]
    return [{"type": "text", "text": request.document, "cache_control": cache_marker()}, task]


def _output_config(effort: str, schema: dict[str, object] | None) -> OutputConfigParam:
    """The effort, and the strict JSON schema the answer follows when there is one."""
    config: OutputConfigParam = {"effort": effort_param(effort)}
    if schema is not None:
        config["format"] = {"type": "json_schema", "schema": schema}
    return config


def _text_of(content: Sequence[ContentBlock]) -> str:
    """The answer: its text blocks joined. Blocks are read by type, never by position (a thinking block may come first)."""
    return "".join(b.text for b in content if b.type == "text")


def _checked(message: Message) -> str:
    """The text of a finished message; a refusal is a failure (there is no fallback model)."""
    if message.stop_reason == "refusal":
        d = message.stop_details
        why = " ".join(x for x in ((d.category, d.explanation) if d else ()) if x)
        raise CallFailed(f"refused: {why}" if why else "refused")
    return _text_of(message.content)


class AnthropicClient:
    """Streams from the Anthropic Messages API. The SDK does not retry (`max_retries=0`): `llm.retry` does."""

    def __init__(self, model: str | None = None, timeout: float = 90.0, *,
                 api_key: str | None = None) -> None:
        import anthropic

        self.model = model or Settings.load().model
        self.client = anthropic.AsyncAnthropic(api_key=api_key, timeout=timeout, max_retries=0)

    async def complete(self, request: Request, on_text: Callable[[str], None]) -> Response:
        import anthropic

        # request.cache_key has no meaning here: Anthropic matches the prefix up to the marker, not a routing key.
        try:
            async with self.client.messages.stream(
                model=self.model,
                system=_system(request.system),
                messages=[{"role": "user", "content": _content(request)}],
                thinking=thinking_param(request.effort),
                output_config=_output_config(request.effort, request.schema),
                max_tokens=max_tokens(request.max_output_tokens, request.effort),
            ) as stream:
                async for text in stream.text_stream:  # text only, never thinking
                    on_text(text)
                message = await stream.get_final_message()
        except (anthropic.APIError, TimeoutError) as e:
            raise failure(e) from e
        return Response(_checked(message), message.stop_reason == "max_tokens", usage_of(message.usage))


class AnthropicCompletion:
    """Anthropic Messages, built on first use (needs ANTHROPIC_API_KEY): a plain answer, not streamed. The SDK does not retry."""

    def __init__(self, model: str | None = None, timeout: float = 180.0, *, api_key: str | None = None,
                 log: CallLog | None = None) -> None:
        self.model = model or Settings.load().model
        self.timeout = timeout
        self._api_key = api_key
        self.log = log if log is not None else CallLog()
        self._client: anthropic.AsyncAnthropic | None = None

    async def ask(self, system: str, user: str, purpose: str = "", *, effort: str | None = None,
                  max_tokens: int | None = None) -> str:
        started = time.monotonic()
        try:
            text, usage = await self._ask(system, user, effort or COMPLETION_EFFORT, cap=max_tokens or COMPLETION_MAX_TOKENS)
        except Exception as e:
            self.log.record(purpose or "completion", self.model, Usage(), seconds=time.monotonic() - started,
                            error=f"{type(e).__name__}: {e}")
            raise
        self.log.record(purpose or "completion", self.model, usage, seconds=time.monotonic() - started)
        return text

    async def _ask(self, system: str, user: str, effort: str, *, cap: int) -> tuple[str, Usage]:
        import anthropic

        if self._client is None:
            require_key(self._api_key)
            self._client = anthropic.AsyncAnthropic(api_key=self._api_key, timeout=self.timeout, max_retries=0)
        try:
            message = await self._client.messages.create(
                model=self.model,
                system=_system(system),
                messages=[{"role": "user", "content": user}],
                thinking=thinking_param(effort),
                output_config=_output_config(effort, None),
                max_tokens=max_tokens(cap, effort),
            )
        except (anthropic.APIError, TimeoutError) as e:
            raise failure(e) from e
        return _checked(message), usage_of(message.usage)


class AnthropicPicture:
    """Anthropic Messages with an image, built on first use (needs ANTHROPIC_API_KEY). The SDK does not retry."""

    def __init__(self, model: str | None = None, timeout: float = 120.0, *, api_key: str | None = None,
                 log: CallLog | None = None) -> None:
        self.model = model or Settings.load().model
        self.timeout = timeout
        self._api_key = api_key
        self.log = log if log is not None else CallLog()
        self._client: anthropic.AsyncAnthropic | None = None

    async def read(self, call: PictureCall) -> tuple[str, Usage]:
        started = time.monotonic()
        try:
            text, usage = await self._read(call)
        except Exception as e:
            self.log.record(call.purpose, self.model, Usage(), seconds=time.monotonic() - started, error=f"{type(e).__name__}: {e}")
            raise
        self.log.record(call.purpose, self.model, usage, seconds=time.monotonic() - started)
        return text, usage

    def _sdk(self) -> anthropic.AsyncAnthropic:
        if self._client is None:
            import anthropic

            require_key(self._api_key)
            self._client = anthropic.AsyncAnthropic(api_key=self._api_key, timeout=self.timeout, max_retries=0)
        return self._client

    async def _read(self, call: PictureCall) -> tuple[str, Usage]:
        import base64

        import anthropic

        image: ImageBlockParam = {"type": "image", "source": {
            "type": "base64", "media_type": _media_type(call.mime), "data": base64.b64encode(call.image).decode()}}
        try:
            message = await self._sdk().messages.create(
                model=self.model,
                system=_system(call.system),
                messages=[{"role": "user", "content": [image, {"type": "text", "text": call.task}]}],
                thinking=thinking_param(call.effort),
                output_config=_output_config(call.effort, call.schema),
                max_tokens=max_tokens(PICTURE_MAX_TOKENS, call.effort),
            )
        except (anthropic.APIError, TimeoutError) as e:
            raise failure(e) from e
        return _checked(message), usage_of(message.usage)


_IMAGE_TYPES: dict[str, Literal["image/jpeg", "image/png", "image/gif", "image/webp"]] = {
    "image/jpeg": "image/jpeg", "image/png": "image/png", "image/gif": "image/gif", "image/webp": "image/webp",
}


def _media_type(mime: str) -> Literal["image/jpeg", "image/png", "image/gif", "image/webp"]:
    """The image types the API takes; any other is refused here, not by the API."""
    try:
        return _IMAGE_TYPES[mime]
    except KeyError:
        raise CallFailed(f"the picture type {mime!r} is not one Anthropic reads (jpeg, png, gif, webp)") from None
