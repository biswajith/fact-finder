"""The retry policy of the extraction and Decisions calls. The SDK clients are built with `max_retries=0`, so this is the
only place a call is repeated; the chat, the completions, the picture and the embedder are not retried: a failure reaches the caller.

- A rate limit is retried with exponential backoff, up to `rate_limit_retries` times.
- Any other failure (an API error or a timeout) is retried once.
- Asking again because an answer was incomplete is not a retry: that is the caller's decision (extract/calls.py).
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Generic, TypeVar

from .errors import CallFailed, RateLimited


@dataclass(frozen=True)
class RetryPolicy:
    rate_limit_retries: int = 5
    backoff_base: float = 1.0  # seconds; the wait doubles with each rate limit
    error_retries: int = 1
    timeout: float = 120.0  # seconds one attempt may take


T = TypeVar("T")


@dataclass(frozen=True)
class Outcome(Generic[T]):
    value: T
    retries: int  # attempts that failed before this one


async def call_with_retry(
    attempt: Callable[[], Awaitable[T]],
    policy: RetryPolicy = RetryPolicy(),
    *,
    on_retry: Callable[[str], None] | None = None,
) -> Outcome[T]:
    """Run `attempt` until it succeeds or the policy gives up (then CallFailed). `on_retry` hears why each retry happens."""
    limited = errors = 0
    while True:
        try:
            value = await asyncio.wait_for(attempt(), policy.timeout)
            return Outcome(value, limited + errors)
        except RateLimited:
            limited += 1
            if limited > policy.rate_limit_retries:
                raise CallFailed("rate limited too many times") from None
            await asyncio.sleep(policy.backoff_base * 2 ** (limited - 1))
        except (CallFailed, asyncio.TimeoutError) as e:
            errors += 1
            if errors > policy.error_retries:
                raise CallFailed(str(e) or "timeout") from e
            if on_retry is not None:
                on_retry(f"retrying after error: {e or 'timeout'}")
