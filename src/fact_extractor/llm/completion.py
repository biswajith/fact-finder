"""A plain answer to a system prompt and a user message (the summaries): not streamed, no tools."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Protocol

from ..domain.usage import Usage
from ..settings import Settings
from .calllog import CallLog
from .chat import ChatMessage, require_key
from .openai_client import effort_param

if TYPE_CHECKING:
    import openai

COMPLETION_EFFORT = "low"
COMPLETION_MAX_TOKENS = 8000


class CompletionClient(Protocol):
    async def ask(self, system: str, user: str, purpose: str = "", *, effort: str | None = None,
                  max_tokens: int | None = None) -> str:
        """One plain answer to a system prompt and a user message. `purpose` names the call in the call log; `effort` is the
        reasoning effort (COMPLETION_EFFORT when None); `max_tokens` caps the
        answer (COMPLETION_MAX_TOKENS when None)."""
        ...


class OpenAICompletion:
    """OpenAI Chat Completions, built on first use (needs OPENAI_API_KEY). The SDK does not retry."""

    def __init__(self, model: str | None = None, timeout: float = 180.0, *, api_key: str | None = None,
                 log: CallLog | None = None) -> None:
        self.model = model or Settings.load().model
        self.timeout = timeout
        self._api_key = api_key
        self.log = log if log is not None else CallLog()
        self._client: openai.AsyncOpenAI | None = None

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
        if self._client is None:
            import openai

            require_key(self._api_key)
            self._client = openai.AsyncOpenAI(api_key=self._api_key, timeout=self.timeout, max_retries=0)
        messages: list[ChatMessage] = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        r = await self._client.chat.completions.create(
            model=self.model,
            messages=messages,
            reasoning_effort=effort_param(effort),
            max_completion_tokens=cap,
        )
        usage = Usage()
        if r.usage is not None:
            details = r.usage.prompt_tokens_details
            usage = Usage(r.usage.prompt_tokens, (details.cached_tokens or 0) if details else 0, r.usage.completion_tokens)
        return r.choices[0].message.content or "", usage
