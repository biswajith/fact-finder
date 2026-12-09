"""What every OpenAI client shares: the token counts of an answer, and the app's error for an SDK error."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..domain.usage import Usage
from .errors import CallFailed, RateLimited

if TYPE_CHECKING:
    import openai
    from openai.types import CompletionUsage


def usage_of(u: CompletionUsage | None) -> Usage:
    """All input tokens, the part read from the prompt cache (0 when the API does not say), and the output tokens."""
    if u is None:
        return Usage()
    details = u.prompt_tokens_details
    return Usage(u.prompt_tokens, (details.cached_tokens or 0) if details else 0, u.completion_tokens)


def failure(e: openai.OpenAIError | TimeoutError) -> RateLimited | CallFailed:
    """The app's error for an SDK error: a rate limit is RateLimited (backed off by `llm.retry`), the rest CallFailed."""
    import openai

    return RateLimited(str(e)) if isinstance(e, openai.RateLimitError) else CallFailed(str(e))
