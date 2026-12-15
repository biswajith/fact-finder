"""Shortening text for messages and logs. One function for each of the three jobs."""

from __future__ import annotations

from ..domain.types import Json

LOG_STRING = 300
LOG_ITEMS = 20
LOG_DEPTH = 4


def clip(text: object, n: int = 70) -> str:
    """`text` on one line, at most `n` characters, with an ellipsis where it was cut."""
    one = " ".join(str(text).split())
    return one if len(one) <= n else one[: n - 1] + "…"


def flat(text: object) -> str:
    """`text` on one line, whole."""
    return " ".join(str(text).split())


def clip_words(text: str, words: int) -> str:
    """At most `words` words of text, with an ellipsis when cut. Problem texts never carry long raw phrases."""
    w = text.split()
    return " ".join(w[:words]) + (" ..." if len(w) > words else "")


def clip_json(value: Json, depth: int = 0) -> Json:
    """Shorten a tool's arguments for the chat log: strings over 300 characters are cut, long lists trimmed."""
    if isinstance(value, str):
        return value if len(value) <= LOG_STRING else value[:LOG_STRING] + "..."
    if depth > LOG_DEPTH:
        return "..."
    if isinstance(value, list):
        out: list[Json] = [clip_json(x, depth + 1) for x in value[:LOG_ITEMS]]
        return out + ["..."] if len(value) > LOG_ITEMS else out
    if isinstance(value, dict):
        return {str(k): clip_json(x, depth + 1) for k, x in value.items()}
    return value
