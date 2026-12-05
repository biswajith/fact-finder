"""Token counts of one model call."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Usage:
    """Plain, not frozen: callers add up the usage of several calls.

    `input_tokens` is ALL input tokens, cache reads and cache writes included (OpenAI's meaning; a provider that reports only
    the uncached tail is added up by its client). `cached_tokens` is the part read from the prompt cache;
    `cache_write_tokens` the part written to it (priced above input on Anthropic; OpenAI reports none).
    """

    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    cache_write_tokens: int = 0
