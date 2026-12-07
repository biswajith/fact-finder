"""A calendar the chat makes: dated facts as events, checked and stored (DECISIONS 9.45).

The model names each event and the one fact that states its date. Code reads the date and the time from that fact, the way the
timeline does (`ledger.listing`): from the current value when the bid team changed the fact's keyed value and it names a date,
else from the fact's own text. The model gives a date only to say which one a fact that names several means. An event is kept
only when its fact names that date and every figure of its name is in the fact; anything else is dropped and said why.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from datetime import date, datetime, timezone

from ..domain.records import Rec, page_labels, sub, text
from ..domain.types import Json
from ..ledger.listing import when
from ..store import read_json_or, write_json
from ..store.layout import BidPaths
from ..summaries.check import readable, sources_of
from ..text import dates, missing_values
from .args import CalendarArgs, CalendarEventArgs
from .errors import ToolError

_ID = re.compile(r"k_[0-9a-f]{10}")


def _stated(fact: Rec) -> str:
    """The text that dates a fact: its current value when the bid team changed it and that names a date, else its own text."""
    now = text(sub(fact, "value_now"), "value")
    return now if dates(now) else text(fact, "text")


def _day(e: CalendarEventArgs, named: list[str]) -> tuple[str, str]:
    """The date of the event among the dates its fact names, or why there is none."""
    if e.date is None:
        return (named[0], "") if len(named) == 1 else ("", f"its fact names {len(named)} dates ({', '.join(named)}); give date to say which")
    try:
        date.fromisoformat(e.date)
    except ValueError:
        return "", f"date {e.date!r} is not written YYYY-MM-DD; its fact names {', '.join(named)}"
    if e.date not in named:
        return "", f"its fact does not name {e.date}; it names {', '.join(named)}"
    return e.date, ""


def _event(e: CalendarEventArgs, facts: dict[str, Rec], seen: set[tuple[str, str]]) -> tuple[Rec | None, str]:
    """The event as it will be stored, or why it cannot be."""
    fact = facts.get(e.fact_id)
    if fact is None:
        return None, "it cites no fact the bid has"
    stated = _stated(fact)
    named = dates(stated)
    if not named:
        return None, "its fact names no date"
    missing = sorted(readable(v) for v in missing_values(e.name, [*sources_of([fact]), stated]))
    if missing:
        return None, f"{', '.join(missing)} is not in the fact it cites"
    day, why = _day(e, named)
    if why:
        return None, why
    if (e.fact_id, day) in seen:
        return None, "the same event is given twice"
    seen.add((e.fact_id, day))
    _, label, time = when(stated if len(named) == 1 else day)
    return {"name": e.name, "date": day, "label": label, "time": time, "fact_id": e.fact_id, "text": text(fact, "text"),
            "page": page_labels(fact)}, ""


def check_calendar(a: CalendarArgs, visible: Sequence[Rec]) -> Rec:
    """The calendar as it will be shown and downloaded, with what was dropped and why. A ToolError when no event is left."""
    facts = {text(f, "fact_id"): f for f in visible}
    kept: list[Json] = []
    dropped: list[Json] = []
    seen: set[tuple[str, str]] = set()
    for e in a.events:
        event, why = _event(e, facts, seen)
        if event is None:
            dropped.append(f"{e.name}: {why}")
        else:
            kept.append(event)
    if not kept:
        raise ToolError("nothing could be put in the calendar: " + "; ".join(str(d) for d in dropped))
    kept.sort(key=lambda x: (text(x, "date"), text(x, "time") or "99:99") if isinstance(x, dict) else ("", ""))
    return {"title": a.title, "events": kept, "dropped": dropped}


def store_calendar(paths: BidPaths, calendar: Rec) -> Rec:
    out: Rec = {**calendar, "created": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    out["id"] = "k_" + hashlib.sha1(json.dumps(out, sort_keys=True).encode()).hexdigest()[:10]
    write_json(paths.calendar(text(out, "id")), out)
    return out


def stored_calendars(paths: BidPaths) -> set[str]:
    """The IDs of the calendars the bid has stored."""
    folder = paths.calendars
    return {p.stem for p in folder.glob("k_*.json")} if folder.is_dir() else set()


def stored_calendar(paths: BidPaths, calendar_id: str) -> Rec | None:
    """A stored calendar; None when the bid has no such one (or the ID is not one)."""
    if not _ID.fullmatch(calendar_id):
        return None
    raw = read_json_or(paths.calendar(calendar_id), None)
    return raw if isinstance(raw, dict) else None
