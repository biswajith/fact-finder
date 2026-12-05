"""A chart the chat draws: a line, bar or Gantt chart of values the bid's facts state, checked and stored (DECISIONS 1.18).

The model writes each value itself, as a tool argument, so it can round, add up, convert or misread one. Code keeps a value only
when it cites facts the bid has and every figure of it (the number and its label, or a task's dates) is in those facts, with the
figure check of the summaries (`missing_values`). Anything else is dropped and said why; nothing unbacked is drawn.

A Gantt task a fact places only as a time after another ("30 days after the preceding event") names that task and the offset;
the offset is checked like any figure, and code, not the model, counts the date. Such a task is drawn as estimated.
"""

from __future__ import annotations

import calendar
import hashlib
import json
import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

from ..domain.records import Rec, strs, text
from ..domain.types import Json
from ..store import read_json_or, write_json
from ..store.layout import BidPaths
from ..summaries.check import readable, sources_of
from ..text import clip, missing_values
from .args import CHART_KINDS, ChartArgs, ChartPointArgs, ChartTaskArgs
from .errors import ToolError

_ID = re.compile(r"c_[0-9a-f]{10}")
_UNIT = {"days": "day", "weeks": "week", "months": "month"}
_TIME_AFTER = re.compile(rf"\b\d+\s+(?:{'|'.join(_UNIT.values())})s?\b[^.;]*\bafter\b", re.I)
_NOT_CALENDAR = re.compile(r"\b(business|working)\s+days?\b", re.I)


def number_text(value: float) -> str:
    """A value as the check reads it: 2000.0 is 2000, not 2000.0."""
    return str(int(value)) if value.is_integer() else repr(value)


@dataclass
class _Check:
    """What one chart's values are checked against, and what was drawn and dropped so far."""

    facts: dict[str, Rec]
    disputed: Collection[str]  # facts in an open conflict
    kept: list[Rec] = field(default_factory=list)
    dropped: list[str] = field(default_factory=list)
    quoted: dict[str, str] = field(default_factory=dict)  # the cited facts of a dropped value: what they do say

    def texts(self, fact_ids: Sequence[str]) -> list[str]:
        cited = [self.facts[i] for i in fact_ids if i in self.facts]
        return sources_of(cited)

    def why(self, claim: str, fact_ids: Sequence[str]) -> str | None:
        """Why a value cannot be drawn, or None when its facts hold every figure of it."""
        if not any(i in self.facts for i in fact_ids):
            return "it cites no fact the bid has"
        missing = sorted(readable(v) for v in missing_values(claim, self.texts(fact_ids)))
        return f"{', '.join(missing)} is not in the facts it cites" if missing else None

    def drop(self, said: str, fact_ids: Sequence[str]) -> None:
        self.dropped.append(said)
        self.quoted.update({i: clip(text(self.facts[i], "text"), 300) for i in fact_ids if i in self.facts})

    def keep(self, drawn: Rec) -> None:
        drawn["disputed"] = any(i in self.disputed for i in strs(drawn, "fact_ids"))
        self.kept.append(drawn)


def _iso(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def _later(day: date, offset: int, unit: str) -> date:
    if unit == "months":
        month = day.month - 1 + offset
        year, month = day.year + month // 12, month % 12 + 1
        return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))
    return day + timedelta(days=offset * (7 if unit == "weeks" else 1))


def _point(c: _Check, p: ChartPointArgs, seen: set[tuple[str, str]]) -> None:
    series = (p.series or "").strip()
    what = f"{series + ': ' if series else ''}{p.label} = {number_text(p.value)}"
    why = "the same point is given twice" if (series, p.label) in seen else c.why(f"{p.label} {number_text(p.value)}", p.fact_ids)
    if why:
        c.drop(f"{what}: {why}", p.fact_ids)
        return
    seen.add((series, p.label))
    c.keep({"label": p.label, "value": p.value, "series": series, "fact_ids": [*p.fact_ids]})


def _dated(c: _Check, t: ChartTaskArgs) -> tuple[Rec | None, str]:
    """A task the facts give dates for: drawn, or why not."""
    if not t.start:
        return None, "no start date: a milestone or deadline gives its one date as start, with no end"
    start, end = _iso(t.start), _iso(t.end)
    if start is None or (t.end and end is None):
        return None, "a date is not written YYYY-MM-DD"
    if end is not None and end < start:
        return None, "it ends before it starts"
    why = c.why(f"{t.start} {t.end or ''}", t.fact_ids)
    if why:
        if any(_TIME_AFTER.search(s) for s in c.texts(t.fact_ids)):
            why = ("its facts give it as a time after another task, not a date: give after (that task's name), offset and "
                   "offset_unit instead")
        return None, why
    return {"task": t.task, "start": t.start, "end": t.end or "", "fact_ids": [*t.fact_ids], "estimated": False}, ""


def _counted(c: _Check, t: ChartTaskArgs) -> tuple[Rec | None, str]:
    """A task the facts place only as a time after another task: its date counted from that task's, or why not."""
    unit = t.offset_unit or "days"
    if t.offset is None or not t.offset.is_integer() or t.offset < 0 or unit not in _UNIT:
        return None, "after needs a whole offset in days, weeks or months"
    anchor = next((k for k in c.kept if text(k, "task").strip().lower() == (t.after or "").strip().lower()), None)
    if anchor is None:
        return None, f"no task {t.after!r} is drawn before it"
    sources = c.texts(t.fact_ids)
    if not any(_UNIT[unit] in s.lower() for s in sources):
        return None, f"the facts it cites do not count in {unit}"
    if any(_NOT_CALENDAR.search(s) for s in sources):
        return None, "the facts it cites count business days, which a calendar cannot place"
    why = c.why(number_text(t.offset), t.fact_ids)
    if why:
        return None, why
    offset = int(t.offset)
    day = _later(date.fromisoformat(text(anchor, "end") or text(anchor, "start")), offset, unit)
    return {"task": t.task, "start": day.isoformat(), "end": "", "fact_ids": [*t.fact_ids], "estimated": True,
            "after": text(anchor, "task"), "offset": f"{offset} {unit if offset != 1 else unit[:-1]}"}, ""


def _task(c: _Check, t: ChartTaskArgs) -> None:
    if t.after and (t.start or t.end):
        drawn, why = None, "give either its dates or a time after another task, not both"
    else:
        drawn, why = _counted(c, t) if t.after else _dated(c, t)
    if drawn is None:
        dates = " to ".join(d for d in (t.start, t.end) if d)
        when = f" after {t.after}" if t.after else f" {dates}" if dates else ""
        c.drop(f"{t.task}{when}: {why}", t.fact_ids)
    else:
        c.keep(drawn)


def _check_all(a: ChartArgs, c: _Check) -> _Check:
    if a.kind == "gantt":
        for t in a.tasks or ():
            _task(c, t)  # in order: a task counted after another needs that one drawn first
        return c
    seen: set[tuple[str, str]] = set()
    for p in a.points or ():
        _point(c, p, seen)
    return c


@dataclass(frozen=True)
class Checked:
    chart: Rec  # what is stored and drawn
    quoted: dict[str, str]  # what the facts of the dropped values say, for the model to read, not stored


def check_chart(a: ChartArgs, visible: Sequence[Rec], disputed: Collection[str] = ()) -> Checked:
    """The chart as it will be drawn, with what was dropped and why. A ToolError when nothing can be drawn; it quotes the facts
    the values cited, so the model can give them again without another lookup."""
    if a.kind not in CHART_KINDS:
        raise ToolError(f"kind must be {', '.join(CHART_KINDS[:-1])} or {CHART_KINDS[-1]}, not {a.kind!r}")
    gantt = a.kind == "gantt"
    if not (a.tasks if gantt else a.points):
        raise ToolError(f"a {a.kind} chart needs {'tasks' if gantt else 'points'}")
    c = _check_all(a, _Check({text(f, "fact_id"): f for f in visible}, disputed))
    if not c.kept:
        said = "; ".join(f"{i}: {q}" for i, q in c.quoted.items())
        raise ToolError("nothing could be drawn: " + "; ".join(c.dropped) + (f". The facts cited say: {said}" if said else ""))
    kept: list[Json] = [*c.kept]
    dropped: list[Json] = [*c.dropped]
    chart: Rec = {"kind": a.kind, "title": a.title, "unit": (a.unit or "") if not gantt else "",
                  "points": [] if gantt else kept, "tasks": kept if gantt else [], "dropped": dropped}
    return Checked(chart, c.quoted)


def store_chart(paths: BidPaths, chart: Rec) -> Rec:
    out: Rec = {**chart, "created": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    out["id"] = "c_" + hashlib.sha1(json.dumps(out, sort_keys=True).encode()).hexdigest()[:10]
    write_json(paths.chart(text(out, "id")), out)
    return out


def stored_charts(paths: BidPaths) -> set[str]:
    """The IDs of the charts the bid has stored."""
    folder = paths.charts
    return {p.stem for p in folder.glob("c_*.json")} if folder.is_dir() else set()


def stored_chart(paths: BidPaths, chart_id: str) -> Rec | None:
    """A stored chart; None when the bid has no such one (or the ID is not one)."""
    if not _ID.fullmatch(chart_id):
        return None
    raw = read_json_or(paths.chart(chart_id), None)
    return raw if isinstance(raw, dict) else None
