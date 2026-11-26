"""Markdown or plain notes, and JSON read as notes."""

from __future__ import annotations

import json
import re

from ..domain.types import Kind
from ..domain.units import SourceUnit
from .split import split_sentences, table_row_text

_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_ITEM = re.compile(r"^\s*(?:[-*+]|\d{1,3}[.)])\s+(.*)$")
_SEPARATOR = re.compile(r"^:?-{2,}:?$")


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _lines_to_paragraphs(lines: list[str]) -> list[str]:
    """Join the lines of one block where a line only wraps the one before it: the line before has no
    closing punctuation and this one starts in lower case. Any other line break is kept, so lines
    that each say something of their own (a speaker's turn, a log entry) are not run together."""
    out: list[str] = []
    for line in lines:
        if out and not re.search(r"[.!?:;\"')\]]$", out[-1]) and line[:1].islower():
            out[-1] += " " + line
        else:
            out.append(line)
    return out


class _Notes:
    """The units so far, the page and section the next one belongs to, and the block being gathered."""

    def __init__(self) -> None:
        self.out: list[SourceUnit] = []
        self.page = 1
        self.label = "0"
        self.section = ""
        self.sections = 0
        self.paragraph: list[str] = []
        self.item: list[str] = []
        self.header: list[str] | None = None

    def add(self, text: str, kind: Kind) -> None:
        text = " ".join(text.split())
        if text:
            self.out.append(SourceUnit(f"n{len(self.out) + 1}", text, kind, self.page, self.label, self.section))

    def flush(self) -> None:
        if self.paragraph:
            for joined in _lines_to_paragraphs(self.paragraph):
                for s, e in split_sentences(joined) or [(0, len(joined))]:
                    self.add(joined[s:e], "sentence")
            self.paragraph.clear()
        if self.item:
            self.add(" ".join(self.item), "list_item")
            self.item.clear()

    def heading(self, level: int, title: str) -> None:
        self.flush()
        self.header = None
        if level == 2:
            self.sections += 1
            if self.out:  # the part before the first ## is a page of its own
                self.page += 1
            self.label = str(self.sections)
        self.section = title
        self.add(title, "heading")

    def table_line(self, stripped: str) -> None:
        self.flush()
        cells = _cells(stripped)
        if all(_SEPARATOR.match(c) for c in cells if c) and any(cells):
            return
        if self.header is None:
            self.header = cells
            return
        self.add(table_row_text(self.header, cells), "table_row")

    def text_line(self, line: str, stripped: str) -> None:
        self.header = None
        m = _ITEM.match(line)
        if m:
            self.flush()
            self.item.append(m.group(1))
        elif self.item and line[:1] in (" ", "\t"):
            self.item.append(stripped)  # a wrapped list item
        else:
            if self.item:
                self.flush()
            self.paragraph.append(stripped.lstrip("> ").strip() if stripped.startswith(">") else stripped)

    def line(self, raw: str) -> None:
        line = raw.rstrip()
        stripped = line.strip()
        h = _HEADING.match(stripped)
        if not stripped:
            self.flush()
            self.header = None
        elif h:
            self.heading(len(h.group(1)), h.group(2).strip())
        elif stripped.startswith("|"):
            self.table_line(stripped)
        else:
            self.text_line(line, stripped)


def cut_notes(text: str) -> list[SourceUnit]:
    """Markdown or plain notes. A heading is a heading unit and sets the section; a list item is one
    unit; a table row is one unit `header: value | header: value`; a paragraph is split into
    sentences. Each `##` section starts a new page, labelled with its number (0 for the part
    before the first one)."""
    notes = _Notes()
    for raw in text.splitlines():
        notes.line(raw)
    notes.flush()
    return notes.out


# --- JSON, read as notes --------------------------------------------------------------------


def _is_identifier(key: str, value: str) -> bool:
    """An ID field (`speakerId`, `call_id`): a code with no words in it, which names a record and says nothing."""
    return key.lower().endswith("id") and not any(c.isspace() for c in value)


def _record_line(record: dict[str, object]) -> str | None:
    flat = [(k, x.strip()) for k, x in record.items() if isinstance(x, str) and x.strip() and not _is_identifier(k, x.strip())]
    if not flat:
        return None
    lone = flat[0][1] if len(flat) == 1 else ""
    # a lone value that reads as words stands alone; an ID or a code keeps its key
    if lone and (" " in lone or lone[-1:] in ".!?"):
        return lone
    return "; ".join(f"{k}: {x}" for k, x in flat)


def _walk(value: object, lines: list[str]) -> None:
    if isinstance(value, dict):
        line = _record_line(value)
        if line is not None:
            lines.append(line)
        for x in value.values():
            if isinstance(x, (dict, list)):
                _walk(x, lines)
    elif isinstance(value, list):
        if value and all(isinstance(x, str) for x in value):
            lines.append(", ".join(x.strip() for x in value if x.strip()))
        else:
            for x in value:
                _walk(x, lines)
    elif isinstance(value, str) and value.strip():
        lines.append(value.strip())


def read_json(data: bytes) -> list[SourceUnit]:
    """JSON: the text values in document order, whatever the keys. A record's text values go on one
    line as `key: value; key: value`, so the words keep what the record says about them; a record with
    one value that reads as words is just those words. Numbers, true/false and ID fields (`speakerId: s1`) are left out. Text that is
    not JSON is read as text."""
    text = data.decode("utf-8-sig", errors="replace")
    try:
        obj: object = json.loads(text)
    except ValueError:
        return cut_notes(text)
    lines: list[str] = []
    _walk(obj, lines)
    return cut_notes("\n\n".join(ln for ln in lines if ln))
