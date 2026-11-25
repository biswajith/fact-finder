"""The summaries file of a bid (`ledger/summaries.json`): the rows of each section, when and from what they were written."""

from __future__ import annotations

from ..bid.manifest import Bid
from ..domain.records import Rec, sub
from ..store import read_json_or, write_json


def read(bid: Bid) -> Rec:
    """The file as `{sections: {key: {rows, generated_at, input_hash, error, ...}}, pinned: []}`, with both keys present."""
    raw = read_json_or(bid.paths.summaries, {})
    data: Rec = dict(raw) if isinstance(raw, dict) else {}
    data["sections"] = sub(data, "sections")
    data.setdefault("pinned", [])
    return data


def write(bid: Bid, data: Rec) -> None:
    with bid.lock:
        write_json(bid.paths.summaries, data, indent=1)


def save_section(bid: Bid, key: str, fields: Rec) -> None:
    """Merge `fields` into one section's record (read, change and write under the bid's lock)."""
    with bid.lock:
        data = read(bid)
        sections = sub(data, "sections")
        sections[key] = {**sub(sections, key), **fields}
        data["sections"] = sections
        write(bid, data)
