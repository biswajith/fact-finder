"""Where outlines are kept: the bid's `chat/outlines/<id>.json`, beside tables and charts."""

from __future__ import annotations

import re

from ..domain.records import Rec
from ..store import read_json_or, write_json
from ..store.layout import BidPaths
from .model import Outline

ID = re.compile(r"o_[0-9a-f]{10}")


def store(paths: BidPaths, outline: Outline) -> Rec:
    """Write the outline under its ID and return what was written."""
    record = outline.to_json()
    write_json(paths.outline(outline.id), record)
    return record


def stored_outlines(paths: BidPaths) -> set[str]:
    """The IDs of the outlines the bid has stored."""
    folder = paths.outlines
    return {p.stem for p in folder.glob("o_*.json")} if folder.is_dir() else set()


def stored_outline(paths: BidPaths, outline_id: str) -> Outline | None:
    """A stored outline; None when the bid has no such one (or the ID is not one)."""
    if not ID.fullmatch(outline_id):
        return None
    raw = read_json_or(paths.outline(outline_id), None)
    return Outline.from_json(raw) if isinstance(raw, dict) else None
