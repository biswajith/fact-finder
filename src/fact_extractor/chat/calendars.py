"""A calendar the chat makes: dated facts as events, checked and stored (DECISIONS 9.45).

The model names each event and the one fact that states its date. Code reads the date and the time from that fact, the way the
timeline does (`ledger.listing`): from the current value when the bid team changed the fact's keyed value and it names a date,
else from the fact's own text. The model gives a date only to say which one a fact that names several means: the first day of that date or span of days. An event is kept
only when its fact names that date and every figure of its name is in the fact; anything else is dropped and said why.

An event a fact gives only as a time after another ("30 days after the preceding event") names that event and the offset. The
offset is checked like any figure and code counts the date (offsets.py); the event is stored as estimated and all-day.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from datetime import date, datetime, timezone

from ..domain.records import Rec, page_labels, sub, text
from ..domain.types import Json
from ..ledger.listing import label, span_label
from ..store import read_json_or, write_json
from ..store.layout import BidPaths
from ..summaries.check import readable, sources_of
from ..text import Span, dates, missing_values, spans, when
from .args import CalendarArgs, CalendarEventArgs
from .errors import ToolError
from .offsets import OFFSET_NEEDED, TIME_AFTER, cannot_count, later, number_text, offset_text, whole

_ID = re.compile(r"k_[0-9a-f]{10}")


def _stated(fact: Rec) -> str:
    """The text that dates a fact: its current value when the bid team changed it and that names a date, else its own text."""
    now = text(sub(fact, "value_now"), "value")
    return now if dates(now) else text(fact, "text")


def _named(found: list[Span]) -> str:
    """The spans a fact names, as the model can give them: "2026-03-09 to 2026-03-13, 2026-03-20, the week of 2026-03-23"."""
    return ", ".join(f"the week of {s.start}" if s.week else f"{s.start} to {s.end}" if s.end else s.start for s in found)


def _span(e: CalendarEventArgs, found: list[Span]) -> tuple[Span | None, str]:
    """The span of the event among the spans its fact names (date is the first day of the one meant), or why there is none."""
    if e.date is None:
        return (found[0], "") if len(found) == 1 else (None, f"its fact names {len(found)} dates or spans ({_named(found)}); give date, the first day of the one meant")
    try:
        date.fromisoformat(e.date)
    except ValueError:
        return None, f"date {e.date!r} is not written YYYY-MM-DD; its fact names {_named(found)}"
    meant = [s for s in found if s.start == e.date]
    if not meant:
        return None, f"its fact names no date or span that starts on {e.date}; it names {_named(found)}"
    if len(meant) > 1:
        return None, f"its fact names more than one span that starts on {e.date} ({_named(meant)}); cite a fact that names only the one meant"
    return meant[0], ""


def _dated(e: CalendarEventArgs, stated: str, found: list[Span]) -> tuple[tuple[str, str, str, str, Rec] | None, str]:
    """The day, last day, label, time and counting of an event its fact dates, or why not. A span of days is all-day."""
    chosen, why = _span(e, found)
    if chosen is None:
        return None, why
    time = when(stated)[1] if len(found) == 1 else ""
    return (chosen.start, chosen.end, span_label(chosen), time, {}), ""


def _counted(e: CalendarEventArgs, sources: list[str], kept: list[Rec]) -> tuple[tuple[str, str, str, str, Rec] | None, str]:
    """The day, last day, label, time and counting of an event its fact gives only as a time after another event, or why not."""
    if e.date is not None:
        return None, "give either date or a time after another event, not both"
    unit = e.offset_unit or "days"
    if e.offset is None or not whole(e.offset, unit):
        return None, OFFSET_NEEDED
    anchor = next((k for k in kept if text(k, "name").strip().lower() == (e.after or "").strip().lower()), None)
    if anchor is None:
        return None, f"no event {e.after!r} is in the calendar before it"
    cannot = cannot_count(sources, unit, "the fact it cites")
    if cannot:
        return None, cannot
    missing = sorted(readable(v) for v in missing_values(number_text(e.offset), sources))
    if missing:
        return None, f"{', '.join(missing)} is not in the fact it cites"
    offset = int(e.offset)
    day = later(date.fromisoformat(text(anchor, "end") or text(anchor, "date")), offset, unit).isoformat()
    counting: Rec = {"estimated": True, "after": text(anchor, "name"), "offset": offset_text(offset, unit)}
    return (day, "", label(day), "", counting), ""


def _event(e: CalendarEventArgs, facts: dict[str, Rec], kept: list[Rec]) -> tuple[Rec | None, str]:
    """The event as it will be stored, or why it cannot be."""
    fact = facts.get(e.fact_id)
    if fact is None:
        return None, "it cites no fact the bid has"
    stated = _stated(fact)
    named = spans(stated)
    sources = [*sources_of([fact]), stated]
    missing = sorted(readable(v) for v in missing_values(e.name, sources))
    absent = f"{', '.join(missing)} is not in the fact it cites"
    if e.after:
        placed, why = _counted(e, sources, kept)
        if placed and missing:
            placed, why = None, absent
    elif not named:
        return None, ("its fact gives a time after another event, not a date: give after (that event's name, earlier in events), "
                      "offset and offset_unit" if any(TIME_AFTER.search(s) for s in sources) else "its fact names no date")
    else:
        placed, why = (None, absent) if missing else _dated(e, stated, named)
    if placed is None:
        return None, why
    day, end, name, time, counting = placed
    if any((text(k, "fact_id"), text(k, "date")) == (e.fact_id, day) for k in kept):
        return None, "the same event is given twice"
    return {"name": e.name, "date": day, "end": end, "label": name, "time": time, "fact_id": e.fact_id, "text": text(fact, "text"),
            "page": page_labels(fact), "estimated": False, "after": "", "offset": "", **counting}, ""


def check_calendar(a: CalendarArgs, visible: Sequence[Rec]) -> Rec:
    """The calendar as it will be shown and downloaded, with what was dropped and why. A ToolError when no event is left. Events
    are checked in the order given: one counted after another needs that one kept before it."""
    facts = {text(f, "fact_id"): f for f in visible}
    kept: list[Rec] = []
    dropped: list[Json] = []
    for e in a.events:
        event, why = _event(e, facts, kept)
        if event is None:
            dropped.append(f"{e.name}: {why}")
        else:
            kept.append(event)
    if not kept:
        raise ToolError("nothing could be put in the calendar: " + "; ".join(str(d) for d in dropped))
    events: list[Json] = [*sorted(kept, key=lambda x: (text(x, "date"), text(x, "time") or "99:99"))]
    return {"title": a.title, "events": events, "dropped": dropped}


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
