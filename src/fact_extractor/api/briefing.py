"""Since your last visit: what changed across the bids, as short lines built from stored data. No model is called.

Each line is one of five kinds: documents read after the given time, values an addendum moved, conflicts that those documents opened,
bids due within two weeks and bids being read now. A line says where it leads: the bid, its Changes page or its Conflicts page.
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Query

from ..bid.manifest import Bid, Manifest
from ..domain.records import Rec, recs, sub
from ..ledger import BadRequest
from .deps import Svc
from .feed import document_rows, moved_count, reading_of
from .services import Services
from .wire import BriefingRow

router = APIRouter()

DAYS = 7  # how far back the briefing looks when no time is given
DUE_DAYS = 14  # a bid due within this many days is listed
MOST = 12


def parse_time(value: str) -> datetime | None:
    """A time written ISO 8601 (`Z` or an offset; a time with none is UTC), or None when it is not one."""
    try:
        found = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return found if found.tzinfo else found.replace(tzinfo=timezone.utc)


def _row(manifest: Manifest, kind: str, words: str, *, to: str = "") -> Rec:
    return {"bid_id": manifest.bid_id, "bid_name": manifest.name, "kind": kind, "text": words, "to": to or f"/bids/{manifest.bid_id}"}


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _read_rows(bid: Bid, manifest: Manifest, news: list[Rec]) -> list[tuple[datetime, Rec]]:
    """The documents read, the values they moved and the conflicts they opened: each as one line for the bid, dated by its newest document."""
    out: list[tuple[datetime, Rec]] = []
    if not news:
        return out
    last = max(parse_time(str(e["at"])) or datetime.min.replace(tzinfo=timezone.utc) for e in news)
    names = [str(e["label"]) for e in news]
    read = f"{names[0]} read" if len(names) == 1 else f"{len(names)} documents read"
    out.append((last, _row(manifest, "read", read, to=f"/bids/{bid.bid_id}/changes")))
    for e in news:
        moved = recs(e, "values")
        if moved:
            out.append((parse_time(str(e["at"])) or last,
                        _row(manifest, "moved", f"{e['label']} moved {moved_count(moved)}",
                             to=f"/bids/{bid.bid_id}/changes")))
    opened = sum(len(recs(e, "raised")) for e in news)
    if opened:
        out.append((last, _row(manifest, "conflicts", f"{_plural(opened, 'conflict', 'conflicts')} opened", to=f"/bids/{bid.bid_id}/conflicts")))
    return out


def _due_row(manifest: Manifest, today: date) -> Rec | None:
    if not manifest.due:
        return None
    left = (date.fromisoformat(manifest.due) - today).days
    if not 0 <= left <= DUE_DAYS:
        return None
    when = "today" if left == 0 else "tomorrow" if left == 1 else f"in {left} days"
    return _row(manifest, "due", f"Due {when}")


def _bid_rows(svc: Services, bid: Bid, *, since: datetime, now: datetime) -> list[tuple[datetime, Rec]]:
    manifest = bid.manifest()
    out: list[tuple[datetime, Rec]] = []
    reading = reading_of(svc, bid)
    if reading is not None:
        out.append((now, _row(manifest, "reading", f"{reading.done} of {reading.of} documents")))
    if bid.paths.facts.is_file():
        rows = document_rows(svc.ledgers.of(bid))
        out += _read_rows(bid, manifest, [sub(e, "fields") for e in rows if (at := parse_time(str(e["at"]))) is not None and at >= since])
    due = _due_row(manifest, now.astimezone().date())  # the reader's day, not UTC's
    if due is not None:
        out.append((now, due))
    return out


def briefing(svc: Services, since: datetime, now: datetime) -> list[BriefingRow]:
    """The lines for every bid, newest first, at most `MOST`."""
    rows: list[tuple[datetime, Rec]] = []
    for bid_id in svc.layout.bid_ids():
        bid = Bid(svc.layout, bid_id)
        if bid.exists():
            rows += _bid_rows(svc, bid, since=since, now=now)
    rows.sort(key=lambda r: r[0], reverse=True)
    return [BriefingRow.model_validate(r) for _t, r in rows[:MOST]]


@router.get("/api/briefing")
async def briefing_route(svc: Svc, since: str | None = Query(default=None)) -> list[BriefingRow]:
    """What changed across the bids since `since` (an ISO 8601 time; the last seven days when it is left out): 400 for a time that is not one."""
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=DAYS) if since is None else parse_time(since)
    if start is None:
        raise BadRequest("since must be a date and time, for example 2026-12-01T09:00:00Z")
    return await asyncio.to_thread(briefing, svc, start, now)
