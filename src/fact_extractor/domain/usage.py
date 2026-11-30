"""Token counts of one model call."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Usage:
    """Plain, not frozen: callers add up the usage of several calls."""

    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
