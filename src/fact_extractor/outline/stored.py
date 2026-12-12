"""Where a built response outline is kept: the bid's `chat/outlines/<id>.json`, beside tables, charts and calendars.

The ID comes from the record itself (the first ten hex digits of the hash of its JSON), so the same outline stored twice is one file.
An answer that leaves the outline as it is stores no new outline: it closes its question in a file beside the record
(`<id>.closed.json`, `close_question`), which the readers of the record read with it. A change that only sets the planning fields (`fields.set_planning`: owner, reviewer, pages, draft due, status) is code only and
starts no run: `replace_outline` writes the changed record over the stored one, under the same ID (the ID is that of the record as it
was first stored). `clear_outlines` removes them all, so the
outline is made again from nothing.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from ..domain.records import Rec, rec_of, text
from ..store import read_json_or, write_json
from ..store.layout import BidPaths

ID = re.compile(r"o_[0-9a-f]{10}")
FILE = re.compile(r"o_[0-9a-f]{10}(\.closed)?\.json")  # a record or the questions of it closed with no change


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


def replace_outline(paths: BidPaths, record: Rec) -> None:
    """Write a changed record over the stored one of the same ID, in place (a change of the planning fields makes no new outline).
    ValueError when the record has no ID or that outline is not stored."""
    if stored_outline(paths, text(record, "id")) is None:
        raise ValueError(f"no outline {text(record, 'id')} for this bid")
    write_json(paths.outline(text(record, "id")), record)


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


def _answers_deep(record: Rec, by_id: dict[str, Rec]) -> int:
    """How many stored outlines the record was made from by answers, one from the other (`answered_from`)."""
    n, seen, at = 0, {text(record, "id")}, text(record, "answered_from")
    while at in by_id and at not in seen:
        n, seen, at = n + 1, seen | {at}, text(by_id[at], "answered_from")
    return n


def latest_outline(paths: BidPaths) -> Rec | None:
    """The stored outline with the latest `created`; None when the bid has none. `created` is to the second, so an outline and the
    one an answer made from it can share it: then the one made by the answer is the later, and its ID settles any other tie, so
    the same files always give the same latest."""
    found = {i: r for i in stored_outlines(paths) if (r := stored_outline(paths, i)) is not None}
    return max(found.values(), key=lambda r: (text(r, "created"), _answers_deep(r, found), text(r, "id")), default=None)


def closed_path(paths: BidPaths, outline_id: str) -> Path:
    """The file of the questions of a stored outline that were answered with no change: `o_x.closed.json`."""
    return paths.outline(outline_id).with_suffix(".closed.json")


def closed_questions(paths: BidPaths, outline_id: str) -> dict[str, Rec]:
    """finding -> {"option", "answer", "at"} for each question of the outline answered with no change; empty when none (or the ID
    is not one)."""
    if not ID.fullmatch(outline_id):
        return {}
    raw = read_json_or(closed_path(paths, outline_id), {})
    return {f: rec_of(v) for f, v in raw.items()} if isinstance(raw, dict) else {}


def close_question(paths: BidPaths, outline_id: str, answer: Rec) -> None:
    """Close one question of a stored outline with an answer that changed nothing (`answer.Answered.answer`): kept with the ones
    closed before. ValueError when the outline is not stored."""
    if stored_outline(paths, outline_id) is None:
        raise ValueError(f"no outline {outline_id} for this bid")
    closed: Rec = {**closed_questions(paths, outline_id), text(answer, "finding"): {
        "option": text(answer, "option"), "answer": text(answer, "answer"), "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}}
    write_json(closed_path(paths, outline_id), closed)


def clear_outlines(paths: BidPaths) -> int:
    """Remove every stored outline of the bid, with the questions closed on each: the bid then has no outline. Returns the files
    removed (0 when there was none)."""
    folder = paths.outlines
    gone = [f for f in folder.iterdir() if FILE.fullmatch(f.name) and f.is_file()] if folder.is_dir() else []
    for f in gone:
        f.unlink()
    return len(gone)
