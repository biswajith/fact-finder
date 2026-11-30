"""Which entries of the correction log count. Pure: the log is a list of entries, oldest first.

An `undo` cancels the entry it targets. An undo cannot itself be undone: the undo entry is never live, so cancelling
it has no effect, and the log is read from the end so the newest undo of an entry decides.
"""

from __future__ import annotations

from .records import Rec, text


def live_entries(log: list[Rec]) -> list[Rec]:
    """The entries that count: not an undo, and not cancelled by an undo. The log is read from the end."""
    undone: set[str] = set()
    for e in reversed(log):
        if e.get("op") == "undo" and text(e, "id") not in undone:
            undone.add(text(e, "target"))
    return [e for e in log if e.get("op") != "undo" and text(e, "id") not in undone]


def undone_ids(log: list[Rec]) -> set[str]:
    """The IDs of entries (not undos) that an undo cancelled."""
    live = {text(e, "id") for e in live_entries(log)}
    return {text(e, "id") for e in log if e.get("op") != "undo" and text(e, "id") not in live}
