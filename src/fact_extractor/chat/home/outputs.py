"""The outputs a bid's lookups made (a table, chart, calendar or summary) and what the Bids-page answer may show of them.

The bid chat's lookups run its read tools, and the output tools store what they make in the bid; that is not a change to the
bid's facts (DECISIONS 14.15). Each output a lookup stored is listed in a MADE part of the bid's block, one line with the marker
to copy (`[[KIND:BID/ID]]`) and the title. `stored_outputs` is what `blocks.clean_home` checks a marker against."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass

from ...domain.records import Rec, text
from ...store import BidPaths
from ...summaries.table import stored_table, stored_tables
from ...summaries.writeup import stored_writeup, stored_writeups
from ..calendars import stored_calendar, stored_calendars
from ..charts import stored_chart, stored_charts

KINDS = ("chart", "calendar", "table", "summary")
_MADE_BY = {"chart": ("chart", "chart_id"), "calendar": ("calendar", "calendar_id"), "table": ("table", "table_id"),
            "summarise": ("summary", "summary_id")}  # tool name -> (kind, the result's key for the ID)


@dataclass(frozen=True)
class Made:
    """One output a lookup stored in a bid."""

    kind: str
    output_id: str
    title: str


def stored_outputs(paths: BidPaths) -> dict[str, set[str]]:
    """The IDs of the outputs the bid has stored, by kind."""
    return {"chart": stored_charts(paths), "calendar": stored_calendars(paths), "table": stored_tables(paths),
            "summary": stored_writeups(paths)}


def _stored(paths: BidPaths, kind: str, output_id: str) -> Rec | None:
    return {"chart": stored_chart, "calendar": stored_calendar, "table": stored_table, "summary": stored_writeup}[kind](paths, output_id)


def made_in(paths: BidPaths, results: Sequence[tuple[str, str]]) -> list[Made]:
    """The outputs the tool results made, in the order made, each once; one the bid does not have stored (a failed call, whose result
    holds no ID) is not listed."""
    out: list[Made] = []
    for name, result in results:
        if name not in _MADE_BY:
            continue
        kind, key = _MADE_BY[name]
        try:
            data = json.loads(result)
        except ValueError:
            continue
        output_id = data.get(key) if isinstance(data, dict) else None
        stored = _stored(paths, kind, output_id) if isinstance(output_id, str) else None
        if stored is not None and isinstance(output_id, str) and all(m.output_id != output_id for m in out):
            out.append(Made(kind, output_id, text(stored, "title") or kind))
    return out


def made_text(bid_id: str, made: Sequence[Made]) -> str:
    """The MADE part of a bid's block: one line for each output, the marker to copy and its title; "" when nothing was made."""
    if not made:
        return ""
    return "MADE\n" + "\n".join(f"[[{m.kind}:{bid_id}/{m.output_id}]] {' '.join(m.title.split())}" for m in made)
