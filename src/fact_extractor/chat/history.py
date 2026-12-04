"""What the model is sent of the earlier conversation, and the key that routes its calls to one prompt cache.

The history is trimmed in blocks, not as a sliding window, so the prefix the API caches stays the same from turn to turn: up to
HISTORY_MAX messages are sent whole; past that the start jumps in steps of HISTORY_BLOCK. The history holds only the text of
questions and answers, never tool results: a follow-up must search again. The one exception is not in the history: after a plan that
waits for a yes and after the chat's own question, the next message is handed the facts planning read (DECISIONS 9.39).
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from pathlib import Path

from ..domain.records import Rec, text
from .prompt import SYSTEM_PROMPT

HISTORY_MAX = 40
HISTORY_MIN = 20
HISTORY_BLOCK = HISTORY_MAX - HISTORY_MIN


def history_start(history: Sequence[Mapping[str, object]]) -> int:
    """Index of the first stored message to send.

    A sliding window (last N) moves its start by one every turn, so the cached prefix would never be reused. Instead, up to
    HISTORY_MAX messages are sent whole. Past that, the start jumps in steps of HISTORY_BLOCK:
    start = floor((n - HISTORY_MIN) / BLOCK) * BLOCK. With MIN 20 and BLOCK 20, n = 41..59 all start at 20 (21..39 messages
    kept), n = 60..79 at 40 (20..39 kept), and so on, so consecutive turns share the start until n crosses a boundary. The
    start is then moved forward to a user message, so an assistant reply is never sent without the question it answers; that
    depends only on messages already stored.
    """
    n = len(history)
    start = 0 if n <= HISTORY_MAX else (n - HISTORY_MIN) // HISTORY_BLOCK * HISTORY_BLOCK
    while start < n and history[start]["role"] != "user":
        start += 1
    return start


def model_history(stored: Sequence[Rec]) -> list[dict[str, str]]:
    """The stored messages as the model sees them (role and text only), trimmed to what is sent."""
    said = [{"role": text(m, "role"), "content": text(m, "text")} for m in stored if text(m, "role") in ("user", "assistant")]
    return said[history_start(said):]


def cache_key(folder: Path) -> str:
    """One key for every call about one bid, so they share a prompt cache. It changes with the system prompt."""
    return "fxchat-" + hashlib.sha256((str(folder.resolve()) + SYSTEM_PROMPT).encode()).hexdigest()[:24]
