"""What every Anthropic client shares: the effort mapping, the cache marker, the token counts and the error mapping.

The clients are built with `max_retries=0`: `llm.retry` is the one retry policy (DECISIONS 1.x, as for OpenAI).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from ..domain.usage import Usage
from ..settings import ENV_ANTHROPIC_KEY, Settings
from .errors import CallFailed, ModelUnavailable, RateLimited

if TYPE_CHECKING:  # the SDK is imported when a client is built, so importing fact_extractor.llm stays light
    import anthropic
    from anthropic.types import CacheControlEphemeralParam, ThinkingConfigParam
    from anthropic.types import Usage as SdkUsage

AnthropicEffort = Literal["low", "medium", "high", "xhigh", "max"]

# The app's effort names (the OpenAI ones) and what each means on Anthropic. `none` and `minimal` turn thinking off and
# run at low effort; Claude Haiku 5.5 accepts thinking off only at high effort or below.
_EFFORTS: dict[str, tuple[bool, AnthropicEffort]] = {
    "none": (False, "low"), "minimal": (False, "low"),
    "low": (True, "low"), "medium": (True, "medium"), "high": (True, "high"), "xhigh": (True, "xhigh"), "max": (True, "max"),
}

# Thinking counts toward max_tokens: a call that thinks gets this much more room, so the answer itself keeps the cap it had.
THINKING_HEADROOM = 8000


def require_key(api_key: str | None) -> None:
    """Raise ModelUnavailable before an Anthropic client is built, so a missing key is a clear message."""
    if not (api_key or Settings.load().has_anthropic_key):
        raise ModelUnavailable(f"{ENV_ANTHROPIC_KEY} is not set")


def _known(effort: str) -> tuple[bool, AnthropicEffort]:
    try:
        return _EFFORTS[effort]
    except KeyError:
        raise ValueError(f"unknown reasoning effort {effort!r}; known: {', '.join(_EFFORTS)}") from None


def thinks(effort: str) -> bool:
    """Whether a call at this effort runs with thinking on."""
    return _known(effort)[0]


def thinking_param(effort: str) -> ThinkingConfigParam:
    return {"type": "adaptive"} if thinks(effort) else {"type": "disabled"}


def effort_param(effort: str) -> AnthropicEffort:
    return _known(effort)[1]


def max_tokens(answer_tokens: int, effort: str) -> int:
    """The `max_tokens` of a call whose answer may take `answer_tokens`: thinking gets its own headroom on top."""
    return answer_tokens + (THINKING_HEADROOM if thinks(effort) else 0)


def cache_marker() -> CacheControlEphemeralParam:
    """A cache breakpoint: everything up to and including the marked block is cached (5-minute TTL)."""
    return {"type": "ephemeral"}


def usage_of(u: SdkUsage | None) -> Usage:
    """Anthropic's `input_tokens` is only the part after the last cache hit. The app counts input the OpenAI way: all of it,
    with `cached_tokens` read from the cache and `cache_write_tokens` written to it."""
    if u is None:
        return Usage()
    read = u.cache_read_input_tokens or 0
    written = u.cache_creation_input_tokens or 0
    return Usage(input_tokens=u.input_tokens + read + written, cached_tokens=read, output_tokens=u.output_tokens,
                 cache_write_tokens=written)


def failure(e: anthropic.AnthropicError | TimeoutError) -> RateLimited | CallFailed:
    """The app's error for an SDK error: a rate limit or an overloaded API is RateLimited (backed off), the rest CallFailed."""
    import anthropic

    if isinstance(e, (anthropic.RateLimitError, anthropic.OverloadedError)):
        return RateLimited(str(e))
    return CallFailed(str(e))
