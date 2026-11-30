"""The `[[source:ID]]` and `[[timeline:IDs]]` lines of an answer.

The interface draws these as blocks from the stored facts, so an ID the bid does not have must never reach it. A timeline keeps
only known IDs (2 to 12 of them) and is dropped whole when fewer than two are left; a source names one known fact. A marker
written inside a sentence gets a line of its own, as the interface reads it.
"""

from __future__ import annotations

import re
from collections.abc import Collection

MAX_TIMELINE_IDS = 12  # facts one [[timeline:...]] block may name

_BLOCK = re.compile(r"^[ \t]*\[\[(source|timeline):([^\[\]\n]*)\]\][ \t]*$", re.M)
_MARK = re.compile(r"\[\[(?:source|timeline):[^\[\]\n]*\]\]")
_SPLIT = re.compile(r"(\[\[(?:source|timeline):[^\[\]\n]*\]\])")
_DROPPED = "\0"


def _own_lines(text: str) -> str:
    lines: list[str] = []
    for line in text.split("\n"):
        if _MARK.search(line) and _MARK.sub("", line).strip():
            lines += [x.strip() for x in _SPLIT.split(line) if x.strip()]
        else:
            lines.append(line)
    return "\n".join(lines)


def clean_blocks(text: str, known_ids: Collection[str]) -> str:
    """The answer without the marker lines that name facts the bid does not have."""

    def fix(m: re.Match[str]) -> str:
        ids = [i.strip() for i in m.group(2).split(",") if i.strip()]
        if m.group(1) == "source":
            return m.group(0) if len(ids) == 1 and ids[0] in known_ids else _DROPPED
        ids = [i for i in ids if i in known_ids][:MAX_TIMELINE_IDS]
        return f"[[timeline:{','.join(ids)}]]" if len(ids) >= 2 else _DROPPED

    out = _BLOCK.sub(fix, _own_lines(text))
    return re.sub(_DROPPED + r"\n?", "", out) if _DROPPED in out else out
