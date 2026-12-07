"""Canonical numbers, dates and times for the number check (docs/DECISIONS.md section 5).

`values(text)` returns a set of canonical tokens. A fact passes when every
token of the fact is in the token set of its cited text. The fact is parsed
strictly (dates consume their parts); the source is parsed generously (a date
also yields its year, day and month numbers, and number words count).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation

from .months import MONTHS

_MON = r"(?P<mon>" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?"
_DAY = r"(?P<day>\d{1,2})(?:st|nd|rd|th)?"
_YEAR = r"(?P<year>\d{4})"

DATE_PATTERNS = [
    re.compile(r"\b(?P<year>\d{4})-(?P<m>\d{1,2})-(?P<day>\d{1,2})\b"),
    re.compile(rf"\b{_MON}\s+{_DAY},?\s+{_YEAR}\b", re.I),
    re.compile(rf"\b{_DAY}(?:\s+of)?\s+{_MON},?\s+{_YEAR}\b", re.I),
    re.compile(r"\b(?P<m>\d{1,2})/(?P<day>\d{1,2})/(?P<year>\d{4})\b"),  # US order
]
# A date written without its year, as notes and calls write them: "5/10", "7/24", "September 16th",
# "16 Sept". Read in a source only (generous), as "md:MM-DD": a fact's full date with the same month
# and day rests on it, since the year comes from the context the writer knew.
_MONTH_DAY_PATTERNS = [
    re.compile(r"(?<![\d/.])(?P<m>\d{1,2})/(?P<day>\d{1,2})(?![\d/])"),
    re.compile(rf"\b{_MON}\s+{_DAY}\b(?!,?\s*\d)", re.I),
    re.compile(rf"\b{_DAY}(?:\s+of)?\s+{_MON}\b(?!,?\s*\d)", re.I),
]
_TIME = re.compile(
    r"\b(?P<h>\d{1,2})(?::(?P<min>\d{2}))?\s*(?P<ap>a\.?\s?m\.?|p\.?\s?m\.?)(?![a-z])"
    r"|\b(?P<h24>[01]?\d|2[0-3]):(?P<min24>[0-5]\d)\b",
    re.I,
)
_SPECIAL_TIME = re.compile(r"\b(noon|midnight)\b", re.I)
_SCALE = {"thousand": 3, "k": 3, "million": 6, "m": 6, "mm": 6, "billion": 9, "bn": 9, "b": 9}
_NUMBER = re.compile(
    r"(?<![\w.])(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)+|\d+)"
    r"(?:st|nd|rd|th)?"
    r"(?:\s*(?P<scale>thousand|million|billion)\b|(?P<sscale>mm|bn|k|m|b)\b)?",
    re.I,
)
_WORDS = {
    w: i
    for i, w in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
        "fifteen sixteen seventeen eighteen nineteen twenty".split()
    )
} | {"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
     "hundred": 100, "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}
_ORDINALS = ("first", "second", "third", "fourth", "fifth")
_TENS = {"twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"}
_BIG = {"thousand": 1000, "million": 1_000_000, "billion": 1_000_000_000}


# --- number words, read whole ("ninety-five thousand") ---------------------------------------


def _run_total(run: list[str]) -> int:
    total = cur = 0
    for w in run:
        if w == "a":
            cur = 1
        elif w == "hundred":
            cur = (cur or 1) * 100
        elif w in _BIG:
            total += (cur or 1) * _BIG[w]
            cur = 0
        elif w != "and":
            cur += _WORDS[w]
    return total + cur


def _close(run: list[str], out: set[str]) -> None:
    """End the run of number words: more than one word is read as one number."""
    while run and run[-1] in ("and", "a"):
        run.pop()
    if len(run) > 1:
        out.add(str(_run_total(run)))
    run.clear()


def _is_unit_word(w: str) -> bool:
    return w in _WORDS and _WORDS[w] < 100 and w not in _ORDINALS


def _clashes(w: str, prev: str | None) -> bool:
    """Whether the number word `w` cannot continue a run ending in `prev` ("five six" are two numbers)."""
    if prev is None or prev in ("hundred", "and", *_BIG):
        return False
    return not (prev in _TENS and 0 < _WORDS[w] < 10)


def _step(w: str, nxt: str, prev: str | None) -> str:
    """What the word `w` does to the run it follows (`prev` is the run's last word if `w` is joined to it
    by spaces or hyphens): "break" (not part of a number), "restart" (it begins a new run) or "extend"."""
    if w == "a":
        return "extend" if nxt in ("hundred", *_BIG) else "break"
    if w == "and":
        return "extend" if prev in ("hundred", *_BIG) and nxt in _WORDS and _WORDS[nxt] < 100 else "break"
    if w == "hundred" or w in _BIG:
        return "extend"
    if _is_unit_word(w):  # a unit after a tens word ("ninety-five"); otherwise a number word starts a new run
        return "restart" if _clashes(w, prev) else "extend"
    return "break"


def _spelled(text: str) -> set[str]:
    """Numbers written out in words, read whole: "ninety-five thousand" -> 95000,
    "two hundred and fifty" -> 250, "a million" -> 1000000. Only runs of more than one
    word are read here; single number words are handled on their own."""
    toks = [(m.group(), m.start(), m.end()) for m in re.finditer(r"[a-z]+", text.lower())]
    out: set[str] = set()
    run: list[str] = []
    for i, (w, start, _end) in enumerate(toks):
        nxt = toks[i + 1][0] if i + 1 < len(toks) else ""
        joined = bool(run) and re.fullmatch(r"[\s-]+", text[toks[i - 1][2]:start] or "x") is not None
        prev = run[-1] if run and joined else None
        verdict = _step(w, nxt, prev)
        if verdict == "break":
            _close(run, out)
            continue
        if verdict == "restart" or (prev is None and run):
            _close(run, out)
        run.append(w)
    _close(run, out)
    return out


# --- dates, times, numbers -------------------------------------------------------------------


def _num(s: str, scale: str | None = None) -> str | None:
    s = s.replace(",", "")
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    if scale:
        d = d.scaleb(_SCALE[scale.lower()])
    d = d.normalize()
    return format(d, "f")


class _Taken:
    """The characters of a text already read as part of a date, a time or a number."""

    def __init__(self, text: str) -> None:
        self._mask = [False] * len(text)

    def take(self, m: re.Match[str]) -> None:
        for i in range(m.start(), m.end()):
            self._mask[i] = True

    def free(self, m: re.Match[str]) -> bool:
        return not any(self._mask[m.start():m.end()])


def _month(g: Mapping[str, str | None]) -> int:
    number = g.get("m")
    if number:
        return int(number)
    return MONTHS[(g.get("mon") or "").lower()]


def _clock(m: re.Match[str]) -> tuple[int, int] | None:
    """Hour (24h) and minute of a time match; None for "13pm" and the like."""
    if m.group("h24") is not None:
        return int(m.group("h24")), int(m.group("min24"))  # "4.2" or "3:1" are not times: 2-digit minute required
    h, mi = int(m.group("h")), int(m.group("min") or 0)
    if not 1 <= h <= 12:
        return None
    pm = m.group("ap").lower().startswith("p")
    return (h % 12) + (12 if pm else 0), mi


class _Scan:
    """One reading of a text: dates, times and numbers, each taking the characters it read."""

    def __init__(self, text: str, generous: bool) -> None:
        self.text, self.generous = text, generous
        self.out: set[str] = set()
        self.taken = _Taken(text)

    def dates(self) -> None:
        for pat in DATE_PATTERNS:
            for m in pat.finditer(self.text):
                if not self.taken.free(m):
                    continue
                g = m.groupdict()
                month, day, year = _month(g), int(g["day"] or 0), int(g["year"] or 0)
                if not (1 <= month <= 12 and 1 <= day <= 31):
                    continue
                self.out.add(f"date:{year:04d}-{month:02d}-{day:02d}")
                if self.generous:
                    self.out.update({str(year), str(day), str(month)})
                self.taken.take(m)

    def month_days(self) -> None:
        for pat in _MONTH_DAY_PATTERNS:
            for m in pat.finditer(self.text):
                if not self.taken.free(m):
                    continue
                g = m.groupdict()
                month, day = _month(g), int(g["day"] or 0)
                if 1 <= month <= 12 and 1 <= day <= 31:
                    self.out.update({f"md:{month:02d}-{day:02d}", str(month), str(day)})
                    self.taken.take(m)

    def times(self) -> None:
        for m in _TIME.finditer(self.text):
            clock = _clock(m) if self.taken.free(m) else None
            if clock is None:
                continue
            h, mi = clock
            self.out.add(f"time:{h:02d}:{mi:02d}")
            if self.generous:
                self.out.update({str(int(m.group("h") or m.group("h24"))), str(mi)})
            self.taken.take(m)
        for m in _SPECIAL_TIME.finditer(self.text):
            self.out.add("time:12:00" if m.group(1).lower() == "noon" else "time:00:00")

    def numbers(self) -> None:
        for m in _NUMBER.finditer(self.text):
            if not self.taken.free(m):
                continue
            scale = m.group("scale") or m.group("sscale")
            n = _num(m.group("num"), scale)
            if n is not None:
                self.out.add(n)
                if self.generous and scale:
                    self.out.add(_num(m.group("num")) or n)
            self.taken.take(m)


def values(text: str, *, generous: bool = False) -> set[str]:
    """The canonical tokens of `text`: dates (`date:YYYY-MM-DD`), times (`time:HH:MM`), plain numbers.
    `generous` is for a source: a date also gives its parts and a year-less day (`md:`), and number words count."""
    scan = _Scan(text, generous)
    scan.dates()
    if generous:
        scan.month_days()
    scan.times()
    scan.numbers()
    if generous:
        scan.out.update(str(_WORDS[w]) for w in re.findall(r"[a-z]+", text.lower()) if w in _WORDS)
        scan.out |= _spelled(text)
    return scan.out


# PDF text often loses the spaces between words ("afterMay 24", "May24 2024 at2pmET",
# "Anestimated30daysafter", form blanks like "___2."), so the word boundaries the
# patterns need are missing. Re-insert a space where a letter or underscore runs into
# a digit, or a lowercase letter into an uppercase one. A digit running into a letter
# is left alone so "10k" and "1st" keep their meaning.
_GLUED = re.compile(r"(?<=[A-Za-z_])(?=\d)|(?<=[a-z])(?=[A-Z])")


def unglue(text: str) -> str:
    return _GLUED.sub(" ", text)


def missing_values(fact: str, sources: list[str]) -> set[str]:
    """Tokens in `fact` not supported by any of the cited `sources`.

    Sources are read both as written and with glued words split apart; the fact is
    parsed as written. Splitting can only add source values, so it never makes a
    fact fail that passed before.
    """
    have: set[str] = set()
    for s in sources:
        have |= values(s, generous=True)
        split = unglue(s)
        if split != s:
            have |= values(split, generous=True)
    return {v for v in values(fact) - have if not (v.startswith("date:") and "md:" + v[10:] in have)}


def dates(claim: str) -> list[str]:
    """Every calendar date a text names (YYYY-MM-DD), earliest first."""
    return sorted(t.split(":", 1)[1] for t in values(claim) if t.startswith("date:"))


def when(claim: str) -> tuple[str, str]:
    """The first calendar date a text names (YYYY-MM-DD) and its time; both empty when it names none. A time is given only
    when the text names a single date."""
    days = dates(claim)
    times = sorted(t.split(":", 1)[1] for t in values(claim) if t.startswith("time:"))
    if not days:
        return "", ""
    return days[0], times[0] if times and len(days) == 1 else ""
