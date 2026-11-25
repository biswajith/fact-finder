"""The month names, once: dates in text are read through this table."""

from __future__ import annotations

_NAMES = (
    ("january", "jan"), ("february", "feb"), ("march", "mar"), ("april", "apr"), ("may",), ("june", "jun"),
    ("july", "jul"), ("august", "aug"), ("september", "sep", "sept"), ("october", "oct"), ("november", "nov"),
    ("december", "dec"),
)

# every spelling (lower case) -> month number 1..12
MONTHS: dict[str, int] = {name: number for number, names in enumerate(_NAMES, start=1) for name in names}

# the three-letter start of each month, for patterns that accept "Sept", "Septem" and the like
STEMS: tuple[str, ...] = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
