"""The marker lines and cites of an answer on the Bids page: `[[source:BID/FACT]]` (a fact, named with its bid) and `[[open:BID]]`
(a button that opens a bid). The page draws them from stored facts and bids, so one the workspace does not have must never
reach it. Every other kind of marker (the bid chat's timeline, summary, chart, outline...) is dropped: those blocks belong to
one bid's chat. A marker written inside a sentence gets a line of its own."""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping

_MARK = re.compile(r"(\[\[[a-z]+:[^\[\]\n]*\]\])")
_PARTS = re.compile(r"\[\[([a-z]+):([^\[\]\n]*)\]\]")
_CITE = re.compile(r"[ \t]?(?<!\[)\[([A-Za-z0-9_-]+)/([fu]_[A-Za-z0-9]+)\](?!\])")


def _kept(marker: str, facts_by_bid: Mapping[str, Collection[str]], bid_ids: Collection[str]) -> bool:
    m = _PARTS.fullmatch(marker)
    if m is None:
        return False
    kind, value = m.group(1), m.group(2).strip()
    if kind == "open":
        return value in bid_ids
    if kind == "source":
        bid, _, fact = value.partition("/")
        return bid in bid_ids and fact in facts_by_bid.get(bid, ())
    return False


def _line(line: str, facts_by_bid: Mapping[str, Collection[str]], bid_ids: Collection[str]) -> list[str]:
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
        elif _kept(piece, facts_by_bid, bid_ids):
            out += [said.strip(), piece] if said.strip() else [piece]
            said = ""
    return [*out, said.strip()] if said.strip() else out


def clean_home(text: str, facts_by_bid: Mapping[str, Collection[str]], bid_ids: Collection[str]) -> str:
    """The answer with only the markers and cites that name a bid in `bid_ids` and, for a fact, a fact that bid has
    (`facts_by_bid`). An inline cite [BID/f_...] is kept on the same terms and dropped otherwise."""

    def cite(m: re.Match[str]) -> str:
        bid, fact = m.group(1), m.group(2)
        return m.group(0) if bid in bid_ids and fact in facts_by_bid.get(bid, ()) else ""

    lines: list[str] = []
    for line in text.split("\n"):
        lines += _line(_CITE.sub(cite, line), facts_by_bid, bid_ids)
    return "\n".join(lines)
