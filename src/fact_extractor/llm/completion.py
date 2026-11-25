"""A plain answer to a system prompt and a user message (the summaries): not streamed, no tools."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from ..settings import Settings
from .chat import ChatMessage, require_key
from .openai_client import effort_param

if TYPE_CHECKING:
    import openai

COMPLETION_EFFORT = "low"
COMPLETION_MAX_TOKENS = 8000


class CompletionClient(Protocol):
    async def ask(self, system: str, user: str) -> str:
        """One plain answer to a system prompt and a user message."""
        ...


class OpenAICompletion:
    """OpenAI Chat Completions, built on first use (needs OPENAI_API_KEY). The SDK does not retry."""

    def __init__(self, model: str | None = None, timeout: float = 180.0, *, api_key: str | None = None) -> None:
        self.model = model or Settings.load().model
        self.timeout = timeout
        self._api_key = api_key
        self._client: openai.AsyncOpenAI | None = None

    async def ask(self, system: str, user: str) -> str:
        if self._client is None:
            import openai

            require_key(self._api_key)
            self._client = openai.AsyncOpenAI(api_key=self._api_key, timeout=self.timeout, max_retries=0)
        messages: list[ChatMessage] = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        r = await self._client.chat.completions.create(
            model=self.model,
            messages=messages,
            reasoning_effort=effort_param(COMPLETION_EFFORT),
            max_completion_tokens=COMPLETION_MAX_TOKENS,
        )
        return r.choices[0].message.content or ""
