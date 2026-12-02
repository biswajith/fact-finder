"""One picture and a task about it: the only call that sends an image (DECISIONS 1.16).

It is its own client, like the chat, the completions and the Decisions calls: `Request` (the extraction calls, and the
harness's facade) stays text only. The answer is structured output (a strict JSON schema), not streamed.
"""

from __future__ import annotations

import base64
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from ..domain.usage import Usage
from ..settings import Settings
from .calllog import CallLog
from .chat import require_key
from .errors import CallFailed, RateLimited
from .openai_client import effort_param

if TYPE_CHECKING:
    import openai

PICTURE_MAX_TOKENS = 6000


@dataclass(frozen=True)
class PictureCall:
    """A picture (PNG, JPEG, GIF or WebP bytes) and what to do with it."""

    image: bytes
    mime: str
    system: str
    task: str  # the text sent with the picture
    schema: dict[str, object]  # the strict JSON schema the answer follows
    effort: str = "medium"
    purpose: str = "PICTURE"  # the call's name in the call log


class PictureClient(Protocol):
    async def read(self, call: PictureCall) -> tuple[str, Usage]:
        """The answer (JSON text that follows `call.schema`) and the tokens it took."""
        ...


def data_url(call: PictureCall) -> str:
    return f"data:{call.mime};base64,{base64.b64encode(call.image).decode()}"


class OpenAIPicture:
    """OpenAI Chat Completions with an image, built on first use (needs OPENAI_API_KEY). The SDK does not retry."""

    def __init__(self, model: str | None = None, timeout: float = 120.0, *, api_key: str | None = None,
                 log: CallLog | None = None) -> None:
        self.model = model or Settings.load().model
        self.timeout = timeout
        self._api_key = api_key
        self.log = log if log is not None else CallLog()
        self._client: openai.AsyncOpenAI | None = None

    async def read(self, call: PictureCall) -> tuple[str, Usage]:
        started = time.monotonic()
        try:
            text, usage = await self._read(call)
        except Exception as e:
            self.log.record(call.purpose, self.model, Usage(), seconds=time.monotonic() - started, error=f"{type(e).__name__}: {e}")
            raise
        self.log.record(call.purpose, self.model, usage, seconds=time.monotonic() - started)
        return text, usage

    def _sdk(self) -> openai.AsyncOpenAI:
        if self._client is None:
            import openai

            require_key(self._api_key)
            self._client = openai.AsyncOpenAI(api_key=self._api_key, timeout=self.timeout, max_retries=0)
        return self._client

    async def _read(self, call: PictureCall) -> tuple[str, Usage]:
        import openai

        try:
            r = await self._sdk().chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": call.system},
                    {"role": "user", "content": [
                        {"type": "text", "text": call.task},
                        {"type": "image_url", "image_url": {"url": data_url(call), "detail": "high"}},
                    ]},
                ],
                reasoning_effort=effort_param(call.effort),
                max_completion_tokens=PICTURE_MAX_TOKENS,
                response_format={"type": "json_schema", "json_schema": {"name": "reading", "schema": call.schema, "strict": True}},
            )
        except openai.RateLimitError as e:
            raise RateLimited(str(e)) from e
        except (openai.APIError, TimeoutError) as e:
            raise CallFailed(str(e)) from e
        usage = Usage()
        if r.usage is not None:
            details = r.usage.prompt_tokens_details
            usage = Usage(r.usage.prompt_tokens, (details.cached_tokens or 0) if details else 0, r.usage.completion_tokens)
        return r.choices[0].message.content or "", usage
