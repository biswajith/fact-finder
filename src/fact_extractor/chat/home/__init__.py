"""The Bids-page chat: read only, with a conversation of its own, over 0 to 5 narrative proposals (bids).

`home_chat` is the entry point (`turn.py`); `HomeAgent` (`agent.py`) is what the API layer builds for it. None of the bid chat's
modules or prompts is changed: this package reuses them (the exploring lookups, the model calls, the history trimming) and adds
only what the Bids page needs. No FastAPI import here.
"""

from __future__ import annotations

from .agent import HomeAgent, HomeBid
from .store import HomeStore
from .turn import MAX_CONTEXT, home_chat

__all__ = ["HomeAgent", "HomeBid", "HomeStore", "MAX_CONTEXT", "home_chat"]
