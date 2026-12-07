"""Where a built response outline is kept: the bid's `chat/outlines/<id>.json`, beside tables, charts and calendars.

The ID comes from the record itself (the first ten hex digits of the hash of its JSON), so the same outline stored twice is one file.
"""

from __future__ import annotations

import hashlib
import json
import re

from ..domain.records import Rec, text
from ..store import read_json_or, write_json
from ..store.layout import BidPaths

ID = re.compile(r"o_[0-9a-f]{10}")


def outline_id(content: Rec) -> str:
    """The ID of a record that has none yet."""
    return "o_" + hashlib.sha1(json.dumps(content, sort_keys=True).encode()).hexdigest()[:10]


def store_outline(paths: BidPaths, record: Rec) -> Rec:
    """Write the record under the ID worked out from it and return what was written. A record that already has an `id` is refused."""
    if "id" in record:
        raise ValueError("the record already has an id")
    out: Rec = {"id": outline_id(record), **record}
    write_json(paths.outline(text(out, "id")), out)
    return out


def stored_outline(paths: BidPaths, outline_id: str) -> Rec | None:
    """A stored outline; None when the bid has no such one (or the ID is not one)."""
    if not ID.fullmatch(outline_id):
        return None
    raw = read_json_or(paths.outline(outline_id), None)
    return raw if isinstance(raw, dict) else None


def stored_outlines(paths: BidPaths) -> set[str]:
    """The IDs of the outlines the bid has stored."""
    folder = paths.outlines
    return {p.stem for p in folder.glob("o_*.json") if ID.fullmatch(p.stem)} if folder.is_dir() else set()


def latest_outline(paths: BidPaths) -> Rec | None:
    """The stored outline with the latest `created`; None when the bid has none."""
    found = [r for r in (stored_outline(paths, i) for i in stored_outlines(paths)) if r is not None]
    return max(found, key=lambda r: text(r, "created"), default=None)
