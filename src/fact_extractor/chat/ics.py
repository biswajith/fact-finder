"""A stored calendar (calendars.py) as an iCalendar file (RFC 5545) that Outlook, Google Calendar and Apple Calendar import.

An event without a time is an all-day event. One with a time is a floating local time (no zone, no `Z`): documents rarely
state a zone, and a zone we guessed would be a wrong hour. It has no end, as a deadline is a moment and no length is stated
(DECISIONS 9.45). An event over a span of days is all-day from its first to its last day. No reminders.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta, timezone

from ..domain.records import Rec, recs, text

_LIMIT = 75  # octets of a line, the line break not counted


def _escape(value: str) -> str:
    """A TEXT value: backslash, semicolon and comma escaped, line breaks as \\n."""
    return (value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n"))


def _fold(line: str) -> str:
    """The line cut into pieces of at most 75 octets, never inside a character; each piece after the first starts with a space."""
    pieces: list[str] = []
    current, size = "", 0
    for ch in line:
        width = len(ch.encode("utf-8"))
        if size + width > _LIMIT:
            pieces.append(current)
            current, size = " ", 1
        current += ch
        size += width
    pieces.append(current)
    return "\r\n".join(pieces)


def _stamp(created: str) -> str:
    try:
        moment = datetime.fromisoformat(created)
    except ValueError:
        moment = datetime.now(timezone.utc)
    return moment.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _event(calendar_id: str, stamp: str, e: Rec) -> list[str]:
    day = date.fromisoformat(text(e, "date"))
    last = date.fromisoformat(text(e, "end") or text(e, "date"))
    time = text(e, "time")
    fact_id = text(e, "fact_id")
    estimated = bool(e.get("estimated"))
    counted = [f"Estimated: {text(e, 'offset')} after {text(e, 'after')}."] if estimated else []
    described = [*counted, text(e, "text"), *([text(e, "page")] if text(e, "page") else []), f"Fact {fact_id}"]
    name = f"{text(e, 'name')} (estimated)" if estimated else text(e, "name")
    lines = ["BEGIN:VEVENT", f"UID:{calendar_id}-{fact_id}-{day:%Y%m%d}@fact-extractor", f"DTSTAMP:{stamp}",
             f"SUMMARY:{_escape(name)}", f"DESCRIPTION:{_escape(chr(10).join(described))}"]
    if time:
        lines.append(f"DTSTART:{day:%Y%m%d}T{time.replace(':', '')}00")
    else:
        lines += [f"DTSTART;VALUE=DATE:{day:%Y%m%d}", f"DTEND;VALUE=DATE:{last + timedelta(days=1):%Y%m%d}"]
    return [*lines, "END:VEVENT"]


def to_ics(calendar: Rec) -> str:
    """The .ics text of a stored calendar: CRLF line ends, lines folded at 75 octets."""
    stamp = _stamp(text(calendar, "created"))
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//fact-extractor//calendar//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             f"X-WR-CALNAME:{_escape(text(calendar, 'title'))}"]
    for e in recs(calendar, "events"):
        lines += _event(text(calendar, "id"), stamp, e)
    lines.append("END:VCALENDAR")
    return "".join(_fold(line) + "\r\n" for line in lines)


def ics_name(calendar: Rec) -> str:
    """The download's file name: the title as an ASCII slug, `calendar.ics` when none is left."""
    ascii_title = unicodedata.normalize("NFKD", text(calendar, "title")).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_title.lower()).strip("-")
    return f"{slug or 'calendar'}.ics"
