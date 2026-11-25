"""Splitting a paragraph into the sentences that become units, and how a table row reads."""

from __future__ import annotations

import re

LONG_SENTENCE_WORDS = 60

_ABBREV = {
    "mr", "mrs", "ms", "dr", "no", "nos", "inc", "ltd", "co", "corp", "llc", "jr", "sr",
    "st", "e.g", "i.e", "etc", "vs", "approx", "dept", "est", "fig", "sec", "art",
    "u.s", "u.s.a", "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept",
    "oct", "nov", "dec", "p.m", "a.m", "ref", "para", "min", "max", "attn", "ph", "tel",
}
_BOUNDARY = re.compile(r"[.!?][\"')\]]*\s+(?=[\"'(\[]?[A-Z0-9])")


def _is_boundary(text: str, start: int, m: re.Match[str]) -> bool:
    """Whether the match ends a sentence that began at `start`, and not an abbreviation or a list marker."""
    before = text[start : m.start() + 1]
    word = re.search(r"([A-Za-z.]+)\.$", before)
    if word and word.group(1).lower().rstrip(".") in _ABBREV:
        return False
    # "Section 4." followed by "2" never happens with \s+, but "4.2" is safe: no space.
    # A single capital initial ("J. Smith") is not a boundary.
    if re.search(r"(?:^|\s)[A-Z]\.$", before):
        return False
    # A list marker ("1.", "a.", "iv.") is part of the item, not a sentence.
    return re.fullmatch(r"\s*\(?(?:\d{1,3}|[a-z]|[ivx]{1,4})[.)]", before, re.I) is None


def split_sentences(text: str) -> list[tuple[int, int]]:
    """Return (start, end) character ranges of sentences in `text`."""
    out: list[tuple[int, int]] = []
    start = 0
    for m in _BOUNDARY.finditer(text):
        if _is_boundary(text, start, m):
            out.append((start, m.start() + 1))
            start = m.end()
    if text[start:].strip():
        out.append((start, len(text)))
    return [(s, e) for s, e in ((_lstrip(text, s), _rstrip(text, e)) for s, e in out) if e > s]


def _lstrip(t: str, s: int) -> int:
    while s < len(t) and t[s].isspace():
        s += 1
    return s


def _rstrip(t: str, e: int) -> int:
    while e > 0 and t[e - 1].isspace():
        e -= 1
    return e


def split_long(text: str, start: int, end: int) -> list[tuple[int, int]]:
    """Split a sentence over 60 words at semicolons (spec 4.1)."""
    if len(text[start:end].split()) <= LONG_SENTENCE_WORDS or ";" not in text[start:end]:
        return [(start, end)]
    parts: list[tuple[int, int]] = []
    s = start
    for m in re.finditer(";", text[start:end]):
        e = start + m.end()
        parts.append((_lstrip(text, s), e))
        s = e
    parts.append((_lstrip(text, s), end))
    return [(a, b) for a, b in parts if text[a:b].strip()]


def escape(text: str) -> str:
    """Source text must never look like an ID tag: square brackets become round (REVIEW.md, "Spec departures" item 2)."""
    return " ".join(text.replace("[", "(").replace("]", ")").split())


def table_row_text(header: list[str], row: list[str]) -> str:
    """Header names next to each cell (spec 4.1). The original text for the anchor map."""
    cells = []
    for i, cell in enumerate(row):
        value = " ".join((cell or "").split())
        if not value:
            continue  # an empty cell says nothing; "Name: " would only be noise
        name = " ".join(header[i].split()) if i < len(header) and header[i].strip() else f"Column {i + 1}"
        cells.append(f"{name}: {value}")
    return " | ".join(cells)
