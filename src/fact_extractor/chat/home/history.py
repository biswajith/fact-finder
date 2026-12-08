"""What the model is sent of the Bids page's conversation: only the messages written with the same bids in context."""

from __future__ import annotations

from collections.abc import Collection, Sequence

from ...domain.records import Rec, strs
from ..history import model_history


def home_history(stored: Sequence[Rec], context: Collection[str]) -> list[dict[str, str]]:
    """The earlier turns whose context is the same set of bids as `context` (a message with no context was about none), trimmed as
    the bid chat's history is (`history.model_history`). A different set of bids is a different question: its answers say nothing
    about these bids."""
    want = set(context)
    return model_history([m for m in stored if set(strs(m, "context")) == want])
