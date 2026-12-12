"""What an Overview card's answer rests on: the facts it cites, and the figures in its prose that no cited fact states.

An answer cites a fact in four ways: a `[f_...]` or `[u_...]` (a fact the team added) in a line of prose, a `[[source:]]` or
`[[timeline:]]` line, and the stored table, chart, calendar or summary a block line names (each row, point, event or claim names
its facts). `card_cites` collects them all, so the staleness hash (`summaries/answer_hash.py`) covers every fact the card shows, not only the ones named in words.

Table, chart, calendar and summary figures were checked against their facts when they were stored. Prose has no such check, so
every prose line with a date, time or number is looked for in the facts it cites (the ones named on that line; a line that names
none is looked for in every cited fact of the answer). A line that has a figure no such fact states is listed as unchecked: the
card still shows it, and the page says it was not verified. Pure but for reading the bid's stored blocks; no model.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from ..domain.records import Rec, recs, strs, text
from ..store.layout import BidPaths
from ..summaries.check import sources_of
from ..summaries.table import stored_table
from ..summaries.writeup import stored_writeup
from ..text import clip, missing_values, values
from .calendars import stored_calendar
from .charts import stored_chart

UNCHECKED_CLIP = 200  # characters of an unchecked line kept

_BLOCK = re.compile(r"^[ \t]*\[\[(source|timeline|summary|chart|calendar|table):([^\[\]\n]*)\]\][ \t]*$")
_OTHER_BLOCK = re.compile(r"^[ \t]*\[\[[a-z]+:[^\[\]\n]*\]\][ \t]*$")
_ID = r"[fu]_[0-9A-Za-z]+"  # a fact ID: `f_` for one read from a document, `u_` for one the team added
_FACT_ID = re.compile(_ID)
_BRACKETED = re.compile(rf"\[\s*{_ID}(?:\s*[,;]\s*{_ID})*\s*\]")
_LEADER = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")  # a list marker is not a figure
_RULE = re.compile(r"^[\s|:-]+$")  # a Markdown table's separator row


@dataclass(frozen=True)
class Cites:
    cited: tuple[str, ...]  # the facts the answer cites that the bid has, in the order they appear
    unknown: tuple[str, ...]  # fact IDs the answer names that the bid does not have
    unchecked: tuple[str, ...]  # prose lines with a figure no cited fact states (clipped)


def _block_ids(kind: str, ids: list[str], paths: BidPaths) -> list[str]:
    """The fact IDs one block line names, directly or through the stored block it points to; none when there is no such block."""
    if kind in ("source", "timeline"):
        return ids
    one = ids[0] if len(ids) == 1 else ""
    if kind == "table":
        found = stored_table(paths, one)
        return [i for r in recs(found or {}, "rows") for i in strs(r, "fact_ids")]
    if kind == "chart":
        found = stored_chart(paths, one)
        return [i for p in [*recs(found or {}, "points"), *recs(found or {}, "tasks")] for i in strs(p, "fact_ids")]
    if kind == "calendar":
        found = stored_calendar(paths, one)
        return [i for e in recs(found or {}, "events") if (i := text(e, "fact_id"))]
    found = stored_writeup(paths, one)
    return [i for s in recs(found or {}, "sections") for i in strs(s, "fact_ids")]


def _figures(line: str) -> str:
    """The line as it is checked for figures: no list marker, no bracketed fact IDs (their digits are not figures)."""
    return _BRACKETED.sub("", _LEADER.sub("", line))


def _unchecked(line: str, facts: Mapping[str, Rec], everything: list[Rec]) -> bool:
    body = _figures(line)
    if not values(body):
        return False
    named = [facts[i] for i in dict.fromkeys(_FACT_ID.findall(line)) if i in facts]
    return bool(missing_values(body, sources_of(named or everything)))


def card_cites(answer: str, facts: Mapping[str, Rec], paths: BidPaths) -> Cites:
    """The cited facts of an answer and its unchecked prose lines. `facts` holds every fact of the bid by ID (a deleted one counts
    as the bid's: the hash sees it change); `paths` is where the bid's tables, charts, calendars and write-ups are stored."""
    named: dict[str, None] = {}
    prose: list[str] = []
    for line in answer.split("\n"):
        block = _BLOCK.match(line)
        if block:
            ids = [i.strip() for i in block.group(2).split(",") if i.strip()]
            named.update(dict.fromkeys(_block_ids(block.group(1), ids, paths)))
        elif line.strip() and not _OTHER_BLOCK.match(line) and not _RULE.match(line):
            prose.append(line)
            named.update(dict.fromkeys(_FACT_ID.findall(line)))
    cited = tuple(i for i in named if i in facts)
    everything = [facts[i] for i in cited]
    return Cites(cited, tuple(i for i in named if i not in facts),
                 tuple(clip(line.strip(), UNCHECKED_CLIP) for line in prose if _unchecked(line, facts, everything)))
