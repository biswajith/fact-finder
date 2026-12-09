"""The record of each run that applied a customer's answer to a conflict (F10, DECISIONS 9.52): `ledger/conflict-runs/<run_id>.json`.

One file for each run, rewritten on every progress event, so the card that polls sees the steps and the entries as they come:
the conflict and the answer (`choice`, the ID of its `resolve` entry), the status (`queued`, `running`, `applied`, `not_applied`,
`failed`, `cancelled`), the tool steps in words, the entries the run wrote (ID and a short line each), the closing line and its
reason, the cost, the error and the times. A run left `queued` or `running` when a server starts was cut off: `interrupt_all`
makes it `failed`. Reads and writes are plain files (the runner works on one event loop). No FastAPI import here."""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from typing import Final

from ..bid.manifest import Bid, stamp
from ..domain.records import Rec, as_list, recs, strs, text
from ..store import Layout, read_json_or, write_json
from ..text.clip import clip

QUEUED: Final = "queued"
RUNNING: Final = "running"
APPLIED: Final = "applied"
NOT_APPLIED: Final = "not_applied"
FAILED: Final = "failed"
CANCELLED: Final = "cancelled"
STATUSES: Final = (QUEUED, RUNNING, APPLIED, NOT_APPLIED, FAILED, CANCELLED)
ACTIVE: Final = (QUEUED, RUNNING)
INTERRUPTED: Final = "interrupted: the server stopped while this run was going; take the answer back or continue in the chat"


def new_run_id() -> str:
    return f"run_{secrets.token_hex(4)}"


@dataclass
class RunRecord:
    """One run, as stored."""

    run_id: str
    conflict_id: str
    choice: str  # the ID of the `resolve` entry the answer made
    status: str = QUEUED
    steps: list[str] = field(default_factory=list)  # the tool steps so far, in words
    entries: list[Rec] = field(default_factory=list)  # what the run wrote: {id, line}
    closing: str = ""  # the last line of its reply: APPLIED or NOT APPLIED: <reason>
    reason: str = ""  # why it was NOT APPLIED
    cost: float = 0.0
    error: str = ""
    queued_at: str = ""
    started_at: str = ""
    finished_at: str = ""

    @property
    def active(self) -> bool:
        return self.status in ACTIVE

    def to_json(self) -> Rec:
        return {"run_id": self.run_id, "conflict_id": self.conflict_id, "choice": self.choice, "status": self.status,
                "steps": [*self.steps], "entries": as_list(self.entries), "closing": self.closing, "reason": self.reason,
                "cost": self.cost, "error": self.error, "queued_at": self.queued_at, "started_at": self.started_at,
                "finished_at": self.finished_at}

    @classmethod
    def from_json(cls, raw: Rec) -> RunRecord | None:
        """The record a stored file holds, or None for a file of another shape."""
        if not text(raw, "run_id") or text(raw, "status") not in STATUSES:
            return None
        cost = raw.get("cost")
        return cls(text(raw, "run_id"), text(raw, "conflict_id"), text(raw, "choice"), text(raw, "status"), strs(raw, "steps"),
                   recs(raw, "entries"), text(raw, "closing"), text(raw, "reason"),
                   float(cost) if isinstance(cost, (int, float)) and not isinstance(cost, bool) else 0.0, text(raw, "error"),
                   text(raw, "queued_at"), text(raw, "started_at"), text(raw, "finished_at"))


def save(bid: Bid, record: RunRecord) -> None:
    write_json(bid.paths.conflict_run(record.run_id), record.to_json())


def read(bid: Bid, run_id: str) -> RunRecord | None:
    raw = read_json_or(bid.paths.conflict_run(run_id), None)
    return RunRecord.from_json(raw) if isinstance(raw, dict) else None


def read_all(bid: Bid) -> list[RunRecord]:
    """Every run of the bid, oldest first."""
    folder = bid.paths.conflict_runs
    if not folder.is_dir():
        return []
    found = [RunRecord.from_json(raw) for raw in (read_json_or(p, None) for p in folder.glob("*.json")) if isinstance(raw, dict)]
    return sorted((r for r in found if r is not None), key=lambda r: (r.queued_at, r.run_id))


def latest_by_conflict(bid: Bid, live_choices: set[str]) -> dict[str, RunRecord]:
    """For each conflict, its newest run whose answer is still in force (`choice` is one of `live_choices`): a run of an answer taken
    back is not the conflict's run any more."""
    out: dict[str, RunRecord] = {}
    for r in read_all(bid):
        if r.choice in live_choices:
            out[r.conflict_id] = r
    return out


def interrupt_all(layout: Layout) -> list[str]:
    """Mark every run left queued or running `failed` (the server that was running it stopped), and return their IDs. Called once at
    server start, as `bid.manifest.release_interrupted` is for documents."""
    done: list[str] = []
    for bid_id in layout.bid_ids():
        bid = Bid(layout, bid_id)
        for r in read_all(bid):
            if r.active:
                r.status, r.error, r.finished_at = FAILED, INTERRUPTED, stamp()
                save(bid, r)
                done.append(r.run_id)
    return done


def entry_line(e: Rec) -> str:
    """One entry the run wrote, in words: what was added, edited, deleted or set, by fact ID or key."""
    op, fact = text(e, "op"), text(e, "fact_id")
    fields = e.get("fields")
    f: Rec = fields if isinstance(fields, dict) else {}
    if op == "set_value":
        return f'Set the value "{text(f, "key")}" to "{clip(text(f, "value"), 80)}"'
    if op == "retire":
        return f'Retired the bid team\'s value "{text(f, "key")}"'
    if op == "delete":
        return f"Deleted fact [{fact}]"
    if op == "add":
        return f"Added fact [{fact}]: {clip(text(f, 'text'), 100)}"
    shown = clip(text(f, "text"), 100)
    return f"Edited fact [{fact}]" + (f": {shown}" if shown else "")


def written_by(entries_of_log: list[Rec], run_id: str) -> list[Rec]:
    """The entries of the log this run wrote (tagged with its ID), each as `{id, line}`."""
    return [{"id": text(e, "id"), "line": entry_line(e)} for e in entries_of_log if text(e, "run") == run_id and e.get("op") != "resolve"]


__all__: list[str] = ["ACTIVE", "APPLIED", "CANCELLED", "FAILED", "NOT_APPLIED", "QUEUED", "RUNNING", "RunRecord", "STATUSES", "entry_line",
                      "interrupt_all", "latest_by_conflict", "new_run_id", "read", "read_all", "save", "written_by"]
