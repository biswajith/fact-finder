"""Tables written for Overview widgets (docs/archive/widget-table-plan.md).

A write-up merges and drops items by design: it is a summary. A table keeps one row for each item the reader asked for,
each row citing the facts it rests on. The model writes the rows (one call for each batch of facts); code checks each row
as a write-up claim is checked, every figure in its cells must be in the facts it cites, drops the rows that fail, puts
the rest in the facts' order, and lists the facts the table was given that no row cites, so the reader sees what it left
out. Stored with the chat's write-ups and charts, under `chat/tables`.
"""

from __future__ import annotations

import asyncio
import csv
import hashlib
import io
import json
import re
import unicodedata
from collections.abc import Sequence
from datetime import datetime, timezone

from ..domain.ids import prompt_hash
from ..domain.records import Rec, items, recs, strs, text
from ..domain.types import Json
from ..llm import CompletionClient
from ..store import read_json_or, write_json
from ..store.layout import BidPaths
from ..text.templates import load
from .check import passes
from .fingerprint import Change
from .parse import CHANGE_ID, change_ids
from .prompt import CHANGES
from .writeup import EFFORT, Ask, catalogue

TABLE_SYSTEM = load("fact_extractor.summaries", "prompts/widget-table.md") + "\n" + CHANGES
BATCH = 60  # facts in one call: a longer table is written in several calls at once and joined


def table_prompt() -> str:
    """Which wording wrote a table: stored with it, never part of its ID."""
    return prompt_hash(TABLE_SYSTEM)


def table_input(about: str, columns: Sequence[str], facts: Sequence[Rec], *, changes: Sequence[Change] = ()) -> str:
    return f"THE TABLE SHOWS\n{about}\n\nCOLUMNS\n{json.dumps(list(columns))}\n\nFACTS\n{catalogue(facts, [], changes)}"


def json_object(raw: str) -> Rec:
    """The JSON object of an answer (a ```json fence is allowed); ValueError when there is none."""
    m = re.search(r"\{.*\}", raw, re.S)
    try:
        data: Json = json.loads(m.group(0)) if m else None
    except json.JSONDecodeError as e:
        raise ValueError("the model's answer is not JSON") from e
    if not isinstance(data, dict):
        raise ValueError("the model's answer is not a JSON object")
    return data


def parse_rows(raw: str, width: int) -> tuple[str, list[Rec]]:
    """The title and rows of an answer, each row with exactly `width` cells (cut, or padded with empty ones)."""
    data = json_object(raw)
    rows: list[Rec] = []
    for r in recs(data, "rows"):
        given = [c.strip() if isinstance(c, str) else "" for c in items(r, "cells")][:width]
        cells: list[Json] = [*given, *[""] * (width - len(given))]
        cited = [i for i in dict.fromkeys(strs(r, "fact_ids"))]
        ids: list[Json] = [i for i in cited if not CHANGE_ID.fullmatch(i.strip())]
        said: list[Json] = [*change_ids(" ".join(i for i in cited if CHANGE_ID.fullmatch(i.strip())))]
        rows.append({"cells": cells, "fact_ids": ids, **({"change_ids": said} if said else {})})
    return text(data, "title").strip(), rows


def check_rows(rows: Sequence[Rec], facts: Sequence[Rec], changes: Sequence[Change] = ()) -> tuple[list[Rec], int]:
    """The rows that hold up, in the facts' order, and how many were dropped: a row that cites no fact it was given, says
    nothing, or has a figure that is not in the facts and changes it cites. A kept row lists the changes it cites (`changes`)."""
    by_id = {text(f, "fact_id"): f for f in facts}
    made = {c.id: c for c in changes}
    order = {fid: n for n, fid in enumerate(by_id)}
    kept: list[Rec] = []
    for r in rows:
        ids: list[Json] = [i for i in strs(r, "fact_ids") if i in by_id]
        cells: list[Json] = [*strs(r, "cells")]
        said = [made[i] for i in strs(r, "change_ids") if i in made]
        if any(cells) and passes(" ".join(strs(r, "cells")), [by_id[i] for i in ids if isinstance(i, str)], said):
            kept.append({"cells": cells, "fact_ids": ids, "changes": [c.as_row() for c in said]})
    kept.sort(key=lambda r: min((order[i] for i in strs(r, "fact_ids")), default=len(order)))
    return kept, len(rows) - len(kept)


def _touching(changes: Sequence[Change], facts: Sequence[Rec]) -> list[Change]:
    """The changes that are about any of these facts."""
    ids = {text(f, "fact_id") for f in facts}
    return [c for c in changes if ids & set(c.fact_ids)]


def uncovered(rows: Sequence[Rec], facts: Sequence[Rec]) -> list[Json]:
    """The facts the table was given that no row cites."""
    cited = {i for r in rows for i in strs(r, "fact_ids")}
    return [{"fact_id": text(f, "fact_id"), "text": text(f, "text")} for f in facts if text(f, "fact_id") not in cited]


async def write_table(client: CompletionClient, paths: BidPaths, ask: Ask, *, columns: Sequence[str]) -> Rec:
    """Write, check and store a table of `ask.facts` with these columns, and return it (with its `id`). ValueError when an
    answer cannot be read or no row holds up."""
    if not ask.facts:
        raise ValueError("no fact to write a table from")
    batches = [ask.facts[i:i + BATCH] for i in range(0, len(ask.facts), BATCH)]
    answers = await asyncio.gather(*(client.ask(TABLE_SYSTEM, table_input(ask.about, columns, b, changes=_touching(ask.changes, b)), "WIDGET_TABLE", effort=EFFORT)
                                     for b in batches))
    parsed = [parse_rows(a, len(columns)) for a in answers]
    rows, dropped = check_rows([r for _, rs in parsed for r in rs], ask.facts, ask.changes)
    if not rows:
        raise ValueError("no row of the table held up against the facts")
    title = next((t for t, _ in parsed if t), "") or ask.about[:80]
    left = uncovered(rows, ask.facts)
    out: Rec = {"about": ask.about, "title": title, "columns": [*columns], "rows": [*rows], "uncovered": left,
                "checks": {"facts": len(ask.facts), "rows": len(rows), "dropped": dropped, "uncovered": len(left)}}
    out["created"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    out["id"] = "t_" + hashlib.sha1(json.dumps(out, sort_keys=True).encode()).hexdigest()[:10]
    out["prompt"] = table_prompt()  # after the ID: it does not take part in it
    write_json(paths.table(text(out, "id")), out)
    return out


def stored_tables(paths: BidPaths) -> set[str]:
    """The IDs of the tables the bid has stored."""
    folder = paths.tables
    return {p.stem for p in folder.glob("t_*.json")} if folder.is_dir() else set()


def stored_table(paths: BidPaths, table_id: str) -> Rec | None:
    """A stored table; None when the bid has no such one (or the ID is not one)."""
    if not re.fullmatch(r"t_[0-9a-f]{10}", table_id):
        return None
    raw = read_json_or(paths.table(table_id), None)
    return raw if isinstance(raw, dict) else None


_NUMBER = re.compile(r"-\s?[£$€]?\d[\d,]*(\.\d+)?\s?%?")


def _safe_cell(cell: str) -> str:
    """A cell a spreadsheet will not run as a formula: one starting with `=`, `+` or `@`, or with `-` when it is not a
    number ("-5%" and "-12.5" are numbers), gets a leading `'` (DECISIONS 9.39)."""
    if cell.startswith(("=", "+", "@")) or (cell.startswith("-") and not _NUMBER.fullmatch(cell)):
        return "'" + cell
    return cell


def table_csv(table: Rec) -> str:
    """A stored table as a CSV file's text: its columns and a Sources column of fact IDs, every cell quoted, every row, UTF-8 with a BOM
    (so Excel reads accents), CRLF lines."""
    out = io.StringIO()
    writer = csv.writer(out, quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    writer.writerow([_safe_cell(c) for c in [*strs(table, "columns"), "Sources"]])
    for r in recs(table, "rows"):
        writer.writerow([_safe_cell(c) for c in [*strs(r, "cells"), "; ".join(strs(r, "fact_ids"))]])
    return "\ufeff" + out.getvalue()


def csv_name(table: Rec) -> str:
    """The download's file name: the title as an ASCII slug, `table.csv` when none is left."""
    ascii_title = unicodedata.normalize("NFKD", text(table, "title")).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_title.lower()).strip("-")
    return f"{slug or 'table'}.csv"
