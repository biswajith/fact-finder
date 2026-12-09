"""Own words that contradict the pick (DECISIONS 9.54, "Closing rules"). Pure: no model, no file.

An answer to a conflict can hold a pick and own words. When the words state a value (or name a citation) that belongs to an option
that was NOT picked, and do not state anything the picked option holds, they contradict the pick, and the conflict run is not worth
a model call: it would close `NOT APPLIED` either way. What an option holds is the code's own record: the `value` of each of its
`set_value` changes and the ID of the citation it names (a contradiction inside one document). An option with neither is not
comparable, and when a picked option is not comparable the check does not fire: the model reads the words, as before.

A value is found in the words as one of three forms, never by loose text matching:
- a date (`2027-03-03`, `3 March 2027`, `March 3, 2027`, `3/3/2027` read day first; a date without a year matches any year);
- a number (`60`, `1,000`, `£1.5`; `60 full users` is the number 60; every number in the value must be in the words);
- any other text, normalised (case and spaces), as whole words.
Spelled-out numbers ("sixty") and other date forms are not read; the model decides those.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from decimal import Decimal, InvalidOperation

from ..domain.records import Rec, flag, recs, text

REASON = "the words contradict the pick"

_MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
_MONTH = "|".join([*_MONTHS, *(m[:3] for m in _MONTHS), "sept"])
_Date = tuple[int | None, int, int]  # (year or None, month, day)

_ISO = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_DAY_FIRST = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MONTH})\b\.?(?:,?\s+(\d{{4}}))?", re.I)
_MONTH_FIRST = re.compile(rf"\b({_MONTH})\b\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(\d{{4}}))?", re.I)
_SLASH = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
_NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")


def _month(name: str) -> int:
    key = name.lower()[:3]
    return next(i for i, m in enumerate(_MONTHS, 1) if m.startswith(key))


def _date_of(pattern: re.Pattern[str], g: tuple[str, ...]) -> _Date:
    if pattern is _ISO:
        return int(g[0]), int(g[1]), int(g[2])
    if pattern is _SLASH:
        return int(g[2]), int(g[1]), int(g[0])
    if pattern is _DAY_FIRST:
        return (int(g[2]) if g[2] else None), _month(g[1]), int(g[0])
    return (int(g[2]) if g[2] else None), _month(g[0]), int(g[1])


def _dates(s: str) -> tuple[set[_Date], str]:
    """The dates in `s`, and `s` with them cut out (so their parts are not read as numbers)."""
    found: set[_Date] = set()
    for pattern in (_ISO, _SLASH, _DAY_FIRST, _MONTH_FIRST):
        found.update(_date_of(pattern, m.groups()) for m in pattern.finditer(s))
        s = pattern.sub(" ", s)
    return {d for d in found if 1 <= d[1] <= 12 and 1 <= d[2] <= 31}, s



def _numbers(s: str) -> set[Decimal]:
    out: set[Decimal] = set()
    for m in _NUMBER.findall(s):
        try:
            out.add(Decimal(m.replace(",", "")).normalize())
        except InvalidOperation:
            continue
    return out


def _same_date(a: _Date, b: _Date) -> bool:
    return a[1:] == b[1:] and (a[0] is None or b[0] is None or a[0] == b[0])


def _plain(s: str) -> str:
    return " ".join(re.sub(r"[^\w.]+", " ", s.lower()).split()).strip(" .")


def _in_words(value: str, own_words: str) -> bool:
    """Whether the words state the value, as a date, a number or whole words."""
    value_dates, value_rest = _dates(value)
    word_dates, word_rest = _dates(own_words)
    if value_dates:
        return any(_same_date(v, w) for v in value_dates for w in word_dates)
    value_numbers = _numbers(value_rest)
    if value_numbers:
        return value_numbers <= _numbers(word_rest)
    plain = _plain(value)
    return bool(plain) and re.search(rf"(?<!\w){re.escape(plain)}(?!\w)", _plain(own_words)) is not None


def _values(option: Rec) -> list[str]:
    """What an option holds that words can state: the values its changes set, and the ID of the citation it names."""
    out = [text(c, "value").strip() for c in recs(option, "changes") if text(c, "op") == "set_value"]
    citation = option.get("citation")
    if isinstance(citation, dict) and text(citation, "id").strip():
        out.append(text(citation, "id").strip())
    return [v for v in out if v]


def contradicts_pick(conflict: Rec, picks: Sequence[int], own_words: str | None) -> bool:
    """Whether own words state a value of an option that was not picked, and none of the picked options'. False without picks, without
    words, when a picked option holds no value, or when the options of the others hold none."""
    options = recs(conflict, "options")
    words = (own_words or "").strip()
    chosen = [options[i] for i in dict.fromkeys(picks) if 0 <= i < len(options)]
    if not words or not chosen or any(flag(o, "question") for o in chosen):
        return False
    picked = [_values(o) for o in chosen]
    if any(not v for v in picked) or any(_in_words(v, words) for vs in picked for v in vs):
        return False
    others = [o for i, o in enumerate(options) if i not in picks and not flag(o, "question")]
    return any(_in_words(v, words) for o in others for v in _values(o))
