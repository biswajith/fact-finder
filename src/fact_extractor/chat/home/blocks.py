"""The marker lines and cites of an answer on the Bids page: `[[source:BID/FACT]]` (a fact, named with its bid), `[[open:BID]]`
(a button that opens a bid) and `[[chart|calendar|table|summary:BID/ID]]` (an output that bid has stored; the bid chat's rule,
DECISIONS 9.6). The page draws them from stored facts, outputs and bids, so one the workspace does not have must never reach it:
a marker without its bid, or for an output not stored, is dropped, never repaired. Every other kind of marker (the bid chat's
timeline, outline...) is dropped: those blocks belong to one bid's chat. A marker written inside a sentence gets a line of its own."""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass

from ...domain.ids import FACT_ID_LOOSE
from .outputs import KINDS

_MARK = re.compile(r"(\[\[[a-z]+:[^\[\]\n]*\]\])")
_PARTS = re.compile(r"\[\[([a-z]+):([^\[\]\n]*)\]\]")
_CITE = re.compile(rf"[ \t]?(?<!\[)\[([A-Za-z0-9_-]+)/({FACT_ID_LOOSE})\](?!\])")


Outputs = Mapping[str, Mapping[str, Collection[str]]]  # bid -> kind (chart, calendar, table, summary) -> stored IDs


@dataclass(frozen=True)
class _Known:
    """What the workspace has: each bid's facts, the bids in the conversation, each bid's stored outputs."""

    facts: Mapping[str, Collection[str]]
    bids: Collection[str]
    outputs: Outputs


def _kept(marker: str, known: _Known) -> bool:
    m = _PARTS.fullmatch(marker)
    if m is None:
        return False
    kind, value = m.group(1), m.group(2).strip()
    if kind == "open":
        return value in known.bids
    if kind == "source":
        bid, _, fact = value.partition("/")
        return bid in known.bids and fact in known.facts.get(bid, ())
    if kind in KINDS:
        bid, _, output = value.partition("/")
        return bid in known.bids and output in known.outputs.get(bid, {}).get(kind, ())
    return False


def _line(line: str, known: _Known) -> list[str]:
    """The lines a line of the answer becomes: itself when it holds no marker, else its text and its kept markers, each marker on
    a line of its own."""
    pieces = _MARK.split(line)
    if len(pieces) == 1:
        return [line]
    out: list[str] = []
    said = ""
    for piece in pieces:
        if not _MARK.fullmatch(piece):
            said += piece
        elif _kept(piece, known):
            out += [said.strip(), piece] if said.strip() else [piece]
            said = ""
    return [*out, said.strip()] if said.strip() else out


def clean_home(text: str, facts_by_bid: Mapping[str, Collection[str]], bid_ids: Collection[str], *, outputs: Outputs | None = None) -> str:
    """The answer with only the markers and cites that name a bid in `bid_ids` and, for a fact, a fact that bid has
    (`facts_by_bid`), for an output, an output of that kind the bid has stored (`outputs`; none when not given). An inline cite [BID/f_...] is kept on the same terms and dropped otherwise."""

    def cite(m: re.Match[str]) -> str:
        bid, fact = m.group(1), m.group(2)
        return m.group(0) if bid in bid_ids and fact in facts_by_bid.get(bid, ()) else ""

    known = _Known(facts_by_bid, bid_ids, outputs or {})
    lines: list[str] = []
    for line in text.split("\n"):
        lines += _line(_CITE.sub(cite, line), known)
    return "\n".join(lines)
