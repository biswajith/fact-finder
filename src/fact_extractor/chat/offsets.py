"""A date a fact gives only as a time after another event ("30 days after the preceding event"), shared by the Gantt chart
(charts.py, DECISIONS 9.37) and the calendar (calendars.py, DECISIONS 9.45).

The model names the event it counts from and the offset the fact states; code checks the offset like any figure and counts the
date itself. Business or working days are refused: neither a chart nor a calendar can place them.
"""

from __future__ import annotations

import calendar
import re
from collections.abc import Sequence
from datetime import date, timedelta

UNIT = {"days": "day", "weeks": "week", "months": "month"}
TIME_AFTER = re.compile(rf"\b\d+\s+(?:{'|'.join(UNIT.values())})s?\b[^.;]*\bafter\b", re.I)
NOT_CALENDAR = re.compile(r"\b(business|working)\s+days?\b", re.I)
OFFSET_NEEDED = "after needs a whole offset in days, weeks or months"


def number_text(value: float) -> str:
    """A value as the check reads it: 2000.0 is 2000, not 2000.0."""
    return str(int(value)) if value.is_integer() else repr(value)


def whole(offset: float | None, unit: str) -> bool:
    """Whether offset is a whole, not negative number and unit one of days, weeks or months."""
    return offset is not None and offset.is_integer() and offset >= 0 and unit in UNIT


def later(day: date, offset: int, unit: str) -> date:
    """The day offset days, weeks or months after day; a month that is too short ends on its last day."""
    if unit == "months":
        month = day.month - 1 + offset
        year, month = day.year + month // 12, month % 12 + 1
        return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))
    return day + timedelta(days=offset * (7 if unit == "weeks" else 1))


def offset_text(offset: int, unit: str) -> str:
    """"30 days", "1 month"."""
    return f"{offset} {unit if offset != 1 else unit[:-1]}"


def cannot_count(sources: Sequence[str], unit: str, cited: str) -> str | None:
    """Why the cited facts (`cited` names them: "the facts it cites") cannot give a count in unit, or None."""
    if not any(UNIT[unit] in s.lower() for s in sources):
        return f"{cited} do not count in {unit}"
    if any(NOT_CALENDAR.search(s) for s in sources):
        return f"{cited} count business days, which a calendar cannot place"
    return None
