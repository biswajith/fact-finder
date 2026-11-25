"""The web layer's view of one bid: its ledger (every change goes through `ledger.Ledger`), the run the pages show, and the
files that are not facts: the section summaries, the chat history and the chat sessions' logs.

Temporary: phase 4 moves the summaries file into `summaries/` and the chat files into `chat/`, and phase 5 replaces this
module with the API layer's own state.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from ..bid.manifest import Bid
from ..ledger import Ledger, NotFound
from ..ledger import entries
from ..store import append_jsonl, atomic_write, read_json_or, read_jsonl
from .pricing import fill_costs
from .runs import Run

SESSION_ID = re.compile(r"^s_[0-9a-f]{12}$")


def _mtime(path: Path) -> int:
    try:
        return path.stat().st_mtime_ns
    except FileNotFoundError:
        return 0


def _lines(path: Path) -> list[dict]:
    return [x for x in read_jsonl(path) if isinstance(x, dict)]


class Space:
    """One bid, as the pages and the chat see it."""

    def __init__(self, bid: Bid, ledger: Ledger | None = None) -> None:
        self.bid = bid
        self.ledger = ledger or Ledger(bid)
        self.lock = bid.lock

    @property
    def folder(self) -> Path:
        return self.bid.folder

    @property
    def facts_path(self) -> Path:
        return self.bid.paths.facts

    def is_bid(self) -> bool:
        return True

    def state(self):
        return self.ledger.state()

    def run(self) -> Run:
        """The build's facts and report as the run the pages show."""
        records = self.ledger.base()
        report = self.ledger.report()
        pages = (report or {}).get("pages") or max((c["page"] for r in records for c in r["citations"] if c["page"]), default=1)
        return Run(self.facts_path, records, report, None, self.bid.bid_id, "bid", int(pages), None)

    def labels(self) -> dict[str, dict]:
        """The labelling pass of a single document by unit ID, from `build/labels.json` when there is one. A bid of
        several documents has none: each document keeps its own."""
        rows = read_json_or(self.bid.paths.build / "labels.json", [])
        return {r["id"]: r for r in rows if isinstance(r, dict) and "id" in r} if isinstance(rows, list) else {}

    # --- summaries file ---------------------------------------------------------------

    def read_summaries(self) -> dict:
        data = read_json_or(self.bid.paths.summaries, {})
        data = data if isinstance(data, dict) else {}
        data.setdefault("sections", {})
        data.setdefault("pinned", [])
        return data

    def write_summaries(self, data: dict) -> None:
        with self.lock:
            atomic_write(self.bid.paths.summaries, json.dumps(data, ensure_ascii=False, indent=1))

    # --- chat history -----------------------------------------------------------------

    @property
    def chat_dir(self) -> Path:
        return self.bid.paths.chat

    @property
    def chat_path(self) -> Path:
        return self.chat_dir / "history.jsonl"

    def chat(self) -> list[dict]:
        return _lines(self.chat_path)

    def append_chat(self, message: dict) -> None:
        with self.lock:
            append_jsonl(self.chat_path, message)

    def clear_chat(self) -> None:
        """Clears the history and ends the chat session; the next message starts a new one. The session's log is kept."""
        with self.lock:
            self.chat_path.unlink(missing_ok=True)
            (self.chat_dir / "current.json").unlink(missing_ok=True)

    # --- chat sessions: one id from the first message to the next clear, a folder of logs per id -------

    def chat_session(self) -> str:
        """The current session's id; the first call after a clear (or ever) starts a new session."""
        with self.lock:
            current = self.chat_dir / "current.json"
            sid = self._current_session()
            if sid and SESSION_ID.match(sid) and (self.chat_dir / sid).is_dir():
                return sid
            sid = entries.new_id("s_", 12)
            meta = {"session_id": sid, "started": entries.now(), "run": str(self.folder)}
            atomic_write(self.chat_dir / sid / "session.json", json.dumps(meta, ensure_ascii=False, indent=1))
            atomic_write(current, json.dumps({"session_id": sid}))
            return sid

    def _session_dir(self, sid: str) -> Path:
        if not SESSION_ID.match(sid or "") or not (self.chat_dir / sid).is_dir():
            raise NotFound(f"no chat session {sid}")
        return self.chat_dir / sid

    def _current_session(self) -> str | None:
        raw = read_json_or(self.chat_dir / "current.json", {})
        sid = raw.get("session_id") if isinstance(raw, dict) else None
        return sid if isinstance(sid, str) else None

    def delete_chat_session(self, sid: str) -> dict:
        """Delete one session's log folder. Deleting the current session also clears the chat, so the next message starts
        a new session rather than continuing a conversation with no log."""
        with self.lock:
            folder = self._session_dir(sid)
            was_current = self._current_session() == sid
            shutil.rmtree(folder)
            if was_current:
                self.clear_chat()
            return {"ok": True, "deleted": [sid], "chat_cleared": was_current}

    def delete_chat_sessions(self) -> dict:
        """Delete every session log of this bid and clear the chat."""
        with self.lock:
            ids = [d.name for d in self.chat_dir.glob("s_*") if SESSION_ID.match(d.name) and d.is_dir()] if self.chat_dir.is_dir() else []
            for sid in ids:
                shutil.rmtree(self.chat_dir / sid)
            self.clear_chat()
            return {"ok": True, "deleted": sorted(ids), "chat_cleared": True}

    def append_chat_events(self, sid: str, events: list[dict]) -> None:
        with self.lock:
            for e in events:
                append_jsonl(self._session_dir(sid) / "events.jsonl", e)

    def chat_events(self, sid: str) -> list[dict]:
        return fill_costs(_lines(self._session_dir(sid) / "events.jsonl"))

    def chat_sessions(self) -> list[dict]:
        """Every session of this bid, newest first, with totals summed from its turn_end events."""
        out = []
        for d in sorted(self.chat_dir.glob("s_*")) if self.chat_dir.is_dir() else []:
            if not SESSION_ID.match(d.name) or not d.is_dir():
                continue
            meta = read_json_or(d / "session.json", {"session_id": d.name})
            meta = meta if isinstance(meta, dict) else {"session_id": d.name}
            ends = [e for e in fill_costs(_lines(d / "events.jsonl")) if e.get("event") == "turn_end"]
            totals: dict[str, float] = {}
            for e in ends:
                for k, v in (e.get("totals") or {}).items():
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        totals[k] = totals.get(k, 0) + v
            totals = {k: round(v, 8) if isinstance(v, float) else v for k, v in totals.items()}
            out.append({**meta, "session_id": d.name, "turns": len(ends), "totals": totals,
                        "_order": (meta.get("started") or "", _mtime(d / "session.json"))})
        cur = self._current_session()
        for s in out:
            s["current"] = s["session_id"] == cur
        out.sort(key=lambda s: s["_order"], reverse=True)  # started is to the second; session.json's write time breaks ties
        for s in out:
            del s["_order"]
        return out


__all__ = ["Space"]
