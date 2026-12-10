"""The chat of a bid on disk: one file for each conversation, `chat/<session id>.jsonl`, and `chat/current.json` naming the one
that is open.

A session runs from the first message to the next "clear chat". Its file is append-only JSON lines: the first line is the
`session` event (when it started), each message of the conversation is a `message` line, and the turn log (`log.py`) writes its
events beside them. Clearing the chat ends the session: the file stays (it is the log), the next message starts a new session.
Deleting a session removes its file; deleting the current one also ends it. No FastAPI import here.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Protocol

from ..bid.manifest import Bid
from ..domain.records import Rec, rec_list, sub, text
from ..domain.types import Json
from ..ledger import NotFound, entries
from ..store import append_jsonl, atomic_write, read_json_or, read_jsonl

SESSION_ID = re.compile(r"^s_[0-9a-f]{12}$")


def _mtime(path: Path) -> int:
    try:
        return path.stat().st_mtime_ns
    except FileNotFoundError:
        return 0


class Conversation(Protocol):
    """What a turn keeps its conversation in: the session it runs in, the messages so far, and where messages and the turn log
    are written. `ChatStore` is the bid's chat; a headless turn (`headless.py`) has its own, that keeps no history."""

    def session(self) -> str: ...

    def messages(self) -> list[Rec]: ...

    def append_message(self, message: Rec) -> None: ...

    def append_events(self, sid: str, events: list[Rec]) -> None: ...


class ChatStore:
    """The conversations of one bid."""

    def __init__(self, bid: Bid) -> None:
        self.bid = bid
        self.lock = bid.lock

    @property
    def folder(self) -> Path:
        return self.bid.paths.chat

    def _file(self, sid: str) -> Path:
        return self.bid.paths.session(sid)

    # --- the current session ---------------------------------------------------------------

    def _current(self) -> str | None:
        raw = read_json_or(self.folder / "current.json", {})
        sid = raw.get("session_id") if isinstance(raw, dict) else None
        return sid if isinstance(sid, str) and SESSION_ID.match(sid) and self._file(sid).is_file() else None

    def session(self) -> str:
        """The current session's id; the first call after a clear (or ever) starts a new session."""
        with self.lock:
            sid = self._current()
            if sid:
                return sid
            sid = entries.new_id("s_", 12)
            append_jsonl(self._file(sid), {"event": "session", "session_id": sid, "started": entries.now(),
                                           "run": str(self.bid.folder)})
            atomic_write(self.folder / "current.json", json.dumps({"session_id": sid}))
            return sid

    def clear(self) -> None:
        """Ends the chat session; the next message starts a new one. The session's log is kept."""
        with self.lock:
            (self.folder / "current.json").unlink(missing_ok=True)

    # --- messages and events --------------------------------------------------------------------

    def _lines(self, sid: str) -> list[Rec]:
        return rec_list(read_jsonl(self._file(sid), strict=False))

    def messages(self) -> list[Rec]:
        """The messages of the current conversation, oldest first."""
        sid = self._current()
        return [sub(e, "message") for e in self._lines(sid) if e.get("event") == "message"] if sid else []

    def append_message(self, message: Rec) -> None:
        with self.lock:
            append_jsonl(self._file(self.session()), {"event": "message", "message": message})

    def append_events(self, sid: str, events: list[Rec]) -> None:
        with self.lock:
            self._check(sid)
            append_jsonl(self._file(sid), *events)

    def _check(self, sid: str) -> None:
        if not SESSION_ID.match(sid or "") or not self._file(sid).is_file():
            raise NotFound(f"no chat session {sid}")

    def events(self, sid: str) -> list[Rec]:
        """The log of a session as it was written (messages and session line left out)."""
        self._check(sid)
        return [e for e in self._lines(sid) if e.get("event") not in ("message", "session")]

    # --- the sessions ------------------------------------------------------------------------------

    def _ids(self) -> list[str]:
        found = self.folder.glob("s_*.jsonl") if self.folder.is_dir() else []
        return sorted(p.stem for p in found if SESSION_ID.match(p.stem))

    def delete(self, sid: str) -> Rec:
        """Delete one session's log. Deleting the current session also clears the chat, so the next message starts a new
        session rather than continuing a conversation with no log."""
        with self.lock:
            self._check(sid)
            was_current = self._current() == sid
            self._file(sid).unlink()
            if was_current:
                self.clear()
            return {"ok": True, "deleted": [sid], "chat_cleared": was_current}

    def delete_all(self) -> Rec:
        """Delete every session log of this bid and clear the chat."""
        with self.lock:
            ids = self._ids()
            for sid in ids:
                self._file(sid).unlink()
            self.clear()
            deleted: list[Json] = [*ids]
            return {"ok": True, "deleted": deleted, "chat_cleared": True}

    def _summary(self, sid: str, current: str | None) -> tuple[Rec, tuple[str, int]]:
        """One session as the list shows it, with the key it sorts by."""
        lines = self._lines(sid)
        meta = next((e for e in lines if e.get("event") == "session"), {})
        ends = [e for e in lines if e.get("event") == "turn_end"]
        totals: dict[str, float] = {}
        for e in ends:
            for k, v in sub(e, "totals").items():
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    totals[k] = totals.get(k, 0) + v
        rounded: Rec = {k: round(v, 8) if isinstance(v, float) else v for k, v in totals.items()}
        found = [text(e, "kind") for e in lines if e.get("event") == "fault"]
        faults: Rec = {kind: found.count(kind) for kind in dict.fromkeys(found)}
        row: Rec = {"session_id": sid, "started": text(meta, "started"), "run": text(meta, "run"), "turns": len(ends),
                    "totals": rounded, "faults": faults, "current": sid == current}
        return row, (text(meta, "started"), _mtime(self._file(sid)))

    def sessions(self) -> list[Rec]:
        """Every session of this bid, newest first, with totals summed from its turn_end events."""
        current = self._current()
        found = [self._summary(sid, current) for sid in self._ids()]
        found.sort(key=lambda s: s[1], reverse=True)  # started is to the second; the file's write time breaks ties
        return [row for row, _ in found]
