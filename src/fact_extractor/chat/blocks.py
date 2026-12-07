"""The `[[source:ID]]`, `[[timeline:IDs]]`, `[[summary:ID]]`, `[[chart:ID]]`, `[[calendar:ID]]`, `[[outline:ID]]`, `[[table:ID]]` and `[[more:LABEL]]` lines of an answer.

The interface draws these as blocks from the stored facts, so an ID the bid does not have must never reach it. A timeline keeps
only known IDs (2 to 12 of them) and is dropped whole when fewer than two are left; a source names one known fact. A marker
written inside a sentence gets a line of its own, as the interface reads it. A summary names one write-up the bid has stored
(DECISIONS 9.36), a chart one chart it has stored (9.37), a calendar one it has stored (9.45), an outline one it has stored, a table one table it has stored (docs/archive/widget-table-plan.md). A more line is a button label that
passes `valid_more_label`; only the last one of a reply stays (9.43).
"""

from __future__ import annotations

import re
from collections.abc import Collection

MAX_TIMELINE_IDS = 12  # facts one [[timeline:...]] block may name

_BLOCK = re.compile(r"^[ \t]*\[\[(source|timeline|summary|chart|calendar|outline|table|more):([^\[\]\n]*)\]\][ \t]*$", re.M)
_MARK = re.compile(r"\[\[(?:source|timeline|summary|chart|calendar|outline|table|more):[^\[\]\n]*\]\]")
_SPLIT = re.compile(r"(\[\[(?:source|timeline|summary|chart|calendar|outline|table|more):[^\[\]\n]*\]\])")
_DROPPED = "\0"
_MORE_LABEL = re.compile(r"Show[A-Za-z0-9' -]*")  # a button label: letters, digits, spaces, hyphens, apostrophes


def valid_more_label(label: str) -> bool:
    """A `[[more:LABEL]]` label: 2 to 6 words, at most 40 characters, starting with Show (DECISIONS 9.43)."""
    words = label.split(" ")
    return len(label) <= 40 and 2 <= len(words) <= 6 and all(words) and words[0] == "Show" and _MORE_LABEL.fullmatch(label) is not None


def _own_lines(text: str) -> str:
    lines: list[str] = []
    for line in text.split("\n"):
        if _MARK.search(line) and _MARK.sub("", line).strip():
            lines += [x.strip() for x in _SPLIT.split(line) if x.strip()]
        else:
            lines.append(line)
    return "\n".join(lines)


def clean_blocks(text: str, known_ids: Collection[str], *, writeups: Collection[str] = (), charts: Collection[str] = (),
                 calendars: Collection[str] = (), outlines: Collection[str] = (), tables: Collection[str] = ()) -> str:
    """The answer without the marker lines that name facts, write-ups, charts, calendars, outlines or tables the bid does not have."""

    def fix(m: re.Match[str]) -> str:
        if m.group(1) == "more":
            return m.group(0) if valid_more_label(m.group(2).strip()) else _DROPPED
        ids = [i.strip() for i in m.group(2).split(",") if i.strip()]
        if m.group(1) in ("summary", "chart", "calendar", "outline", "table"):
            stored = {"summary": writeups, "chart": charts, "calendar": calendars, "outline": outlines, "table": tables}[m.group(1)]
            return m.group(0) if len(ids) == 1 and ids[0] in stored else _DROPPED
        if m.group(1) == "source":
            return m.group(0) if len(ids) == 1 and ids[0] in known_ids else _DROPPED
        ids = [i for i in ids if i in known_ids][:MAX_TIMELINE_IDS]
        return f"[[timeline:{','.join(ids)}]]" if len(ids) >= 2 else _DROPPED

    out = _BLOCK.sub(fix, _own_lines(text))
    kept = [m for m in _BLOCK.finditer(out) if m.group(1) == "more"]
    for m in reversed(kept[:-1]):  # at most one button: the last valid one
        out = out[: m.start()] + _DROPPED + out[m.end():]
    return re.sub(_DROPPED + r"\n?", "", out) if _DROPPED in out else out
