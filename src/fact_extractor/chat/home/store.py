"""The conversation of the Bids page on disk: the files of a bid's chat (`sessions.py`) kept in `_chats/home/`, with a lock of
its own. Each message carries `context`, the IDs of the bids it was about."""

from __future__ import annotations

import json
import threading
from pathlib import Path

from ...ledger import entries
from ...store import Layout, append_jsonl, atomic_write, check_name
from ...store.fs import safe_join
from ..sessions import ChatStore

_LOCKS: dict[str, threading.RLock] = {}
_GUARD = threading.Lock()


class HomeStore(ChatStore):
    """What `ChatStore` does for a bid, for the Bids page's one conversation: session, messages, append_message, append_events,
    clear, sessions, delete."""

    def __init__(self, layout: Layout) -> None:  # the parent's bid is not used: the folder and the file name come from the layout
        self.layout = layout
        with _GUARD:
            self.lock = _LOCKS.setdefault(str(layout.home_chat.resolve()), threading.RLock())

    @property
    def folder(self) -> Path:
        return self.layout.home_chat

    def _file(self, sid: str) -> Path:
        return safe_join(self.folder, check_name(sid) + ".jsonl")

    def session(self) -> str:
        """The current session's id; the first call after a clear (or ever) starts a new session."""
        with self.lock:
            sid = self._current()
            if sid:
                return sid
            sid = entries.new_id("s_", 12)
            append_jsonl(self._file(sid), {"event": "session", "session_id": sid, "started": entries.now(), "run": "home"})
            atomic_write(self.folder / "current.json", json.dumps({"session_id": sid}))
            return sid
