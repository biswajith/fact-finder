"""BLOCKS: one model call over one buyer document. It cuts the document into blocks, gives each a kind, and names the
parts of the proposal the document prescribes, with the criteria that score them.

The model answers one line per block with the unit where the block starts; a block ends where the next one starts, so
there is no end point to check. Code checks what can be checked: each start exists and comes after the last, the
block's label is in its start unit, a part's title and limit are in the unit it cites. What fails a check is kept with
the problem written on it, except a limit or a criterion that cannot be found, which is dropped (a wrong page limit is
worse than none).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from ..domain.units import Unit
from ..structure import build_map
from ..text.templates import load
from .model import KINDS, Block, Part, compact, part_key

SYSTEM = load("fact_extractor.matrix", "prompts/blocks-system.md")

_IDENT = re.compile(
    r"(?i)^\s*(?:(section|article|attachment|appendix|exhibit|schedule|part|volume|tab|annex|form|clause)\s+)?"
    r"([A-Z]{1,3}-\d+(?:\.\d+)*|\d+(?:\.\d+)*\.?|[IVXLC]+\b|[A-Z]\b)")
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_WORD = re.compile(r"[A-Za-z]{4,}")


def layout_lines(units: Sequence[Unit]) -> str:
    """The document's layout for the model, one `LAYOUT <heading unit> | <heading> | <what it holds>` line a section
    (code, from the document map). The units before the first heading are one section with no heading, named by their
    first unit."""
    heads: dict[str, str] = {u.id: " ".join(u.text.split()) for u in units if u.kind == "heading"}
    return "\n".join(f"LAYOUT {s.heading or s.units[0]} | {heads.get(s.heading, '(no heading)')} | {s.description}"
                     for s in build_map(units).sections)


def user_message(label: str, tagged_text: str, layout: str = "") -> str:
    """The document's label, then its layout (when there is one), then its units."""
    return f"Document: {label}\n\n" + (f"{layout}\n\n" if layout else "") + tagged_text


def again_message(question: str, earlier: str, problems: Sequence[str]) -> str:
    """The second ask when the first answer had lines code could not use: the same question, the answer given, and the
    lines to write again."""
    bad = "\n".join(f"- {p}" for p in problems)
    return (f"{question}\n\nYour earlier answer to this question:\n{earlier}\n\nThese lines of it could not be used:\n{bad}\n\n"
            "Answer the question again in the same format. Write every line again, correcting those that could not be used: "
            "each line has exactly the fields its format shows, and no field has a `|` inside it.")


@dataclass(frozen=True)
class Answer:
    blocks: list[Block]
    parts: list[Part]
    problems: list[str]  # lines that could not be used


def label_in(label: str, unit_text: str) -> bool:
    """Whether a block's label can be found at its start: the whole label anywhere in the unit, or its identifier
    ("4.2", "SECTION IV", "Attachment A") at the start, letters and digits only, so a glued "SECTIONIV" still counts."""
    if compact(label) and compact(label) in compact(unit_text):
        return True
    m = _IDENT.match(label)
    if m:
        ident = compact((m.group(1) or "") + m.group(2))
        return bool(ident) and compact(unit_text).startswith(ident)
    words = _WORD.findall(label)[:2]
    return bool(words) and all(compact(w) in compact(unit_text) for w in words)


def part_identity(volume: str, label: str) -> str:
    """What makes two parts the same part though documents word them differently: the volume and the label's
    identifier ("Attachment A", "Section 3"), else the whole label."""
    m = _IDENT.match(label)
    ident = compact((m.group(1) or "") + m.group(2)) if m else compact(label)
    return f"{compact(volume)}|{ident}"


def _words_in(phrase: str, unit_text: str) -> bool:
    body = compact(unit_text)
    if compact(phrase) and compact(phrase) in body:
        return True
    words = [w for w in _WORD.findall(phrase) if w.lower() not in ("with", "from", "that", "this", "their", "your")]
    return bool(words) and all(compact(w) in body for w in words)


def checked_limit(limit: str, unit_text: str) -> bool:
    """A limit is kept only when what it says can be read in the unit it cites: every number in it, or, for a limit
    with no number ("not counted"), its words."""
    numbers = _NUMBER.findall(limit)
    if numbers:
        body = unit_text.replace(",", "")
        return all(n.replace(",", "") in body for n in numbers)
    return _words_in(limit, unit_text)


def _fields(line: str, tag: str, n: int) -> list[str] | None:
    """The n fields after the tag; None when there are fewer. Extra `|` go into the last field."""
    parts = [p.strip() for p in line.split("|")]
    if parts[0].upper() != tag or len(parts) < n + 1:
        return None
    return parts[1:n] + [" | ".join(parts[n:])]


def unit_id(value: str) -> str:
    """A unit ID as the model writes it back: `[d2:p8.5]`, `d2:p8.5` or `p8.5`, to `p8.5`."""
    return re.sub(r"^d\d+:", "", value.strip().strip("[]").strip(), flags=re.I)


def _empty(value: str) -> bool:
    return value in ("", "-", "–", "none", "n/a")


Start = tuple[str, str, str, list[str]]  # unit, label, kind, the problems found with it


def _lines(raw: str, problems: list[str]) -> dict[str, list[list[str]]]:
    """The answer's lines by tag, split into their fields; a line with too few fields is a problem."""
    want = {"BLOCK": 3, "PART": 5, "SCORED": 3}
    out: dict[str, list[list[str]]] = {tag: [] for tag in want}
    for line in (raw or "").splitlines():
        line = line.strip().strip("`")
        head = line.split("|", 1)[0].strip().upper()
        if head not in want:
            continue
        f = _fields(line, head, want[head])
        if f is None:
            problems.append(f"unreadable: {line}")
        else:
            out[head].append(f)
    return out


def _start(f: Sequence[str], anchors: Mapping[str, Unit], *, order: Mapping[str, int], last: str | None,
           problems: list[str]) -> Start | None:
    """One BLOCK line, checked: its unit exists and comes after the last start, its kind is a kind, its label is in its
    start unit (a label that is not is kept, with the problem written on it)."""
    uid, label, kind = unit_id(f[0]), f[1], f[2].lower()
    if uid not in order:
        problems.append(f"no unit {uid}: {' | '.join(f)}")
        return None
    if last is not None and order[uid] <= order[last]:
        problems.append(f"out of order: {' | '.join(f)}")
        return None
    notes: list[str] = []
    if kind not in KINDS:
        notes.append(f"kind {kind!r} is not a kind; taken as background")
        kind = "background"
    if _empty(label):
        label = " ".join(anchors[uid].text.split()[:6])
        notes.append("no label given; named from its first words")
    elif not label_in(label, anchors[uid].text):
        notes.append(f"the label is not in its start unit {uid}")
    return uid, label, kind, notes


def parse(raw: str, anchors: Mapping[str, Unit], *, doc_no: int, lineage: str) -> Answer:
    """The blocks and parts of one answer, checked against the document's units."""
    order = {uid: i for i, uid in enumerate(anchors)}
    problems: list[str] = []
    lines = _lines(raw, problems)
    starts: list[Start] = []
    for f in lines["BLOCK"]:
        got = _start(f, anchors, order=order, last=starts[-1][0] if starts else None, problems=problems)
        if got is not None:
            starts.append(got)
    blocks = _blocks(starts, anchors, order, doc_no=doc_no, lineage=lineage)
    parts = _parts(lines["PART"], anchors, doc_no=doc_no, problems=problems)
    parts = _criteria(parts, lines["SCORED"], anchors, problems=problems)
    return Answer(blocks, parts, problems)


def _blocks(starts: Sequence[Start], anchors: Mapping[str, Unit], order: Mapping[str, int], *,
            doc_no: int, lineage: str) -> list[Block]:
    ids = list(anchors)
    if not ids:
        return []
    found = list(starts)
    if not found or found[0][0] != ids[0]:
        found.insert(0, (ids[0], "Front matter", "background", ["the answer did not start at the first unit"]))
    seen: dict[str, int] = {}
    out: list[Block] = []
    for i, (uid, label, kind, notes) in enumerate(found):
        end = order[found[i + 1][0]] if i + 1 < len(found) else len(ids)
        seen[label] = seen.get(label, 0) + 1
        name = label if seen[label] == 1 else f"{label} ({seen[label]})"
        out.append(Block(f"{lineage}|{name}", doc_no, name, kind, uid, tuple(ids[order[uid]:end]), tuple(notes)))
    return out


def _part(f: Sequence[str], anchors: Mapping[str, Unit], *, doc_no: int, problems: list[str]) -> Part | None:
    """One PART line, checked: the unit it cites exists; its title should be there (kept with a problem when not); its
    limit must be there (dropped when not)."""
    volume, label, title, limit, cite = f[:5]
    cite = unit_id(cite)
    if cite not in anchors:
        problems.append(f"part {label}: no unit {cite}")
        return None
    unit = anchors[cite].text
    volume = "" if _empty(volume) else volume
    label = title if _empty(label) else label  # a part the buyer gives no label is named by its title
    notes: list[str] = []
    if not (_words_in(title, unit) or _words_in(label, unit)):
        notes.append(f"its title is not in {cite}")
    if _empty(limit):
        limit = ""
    elif not checked_limit(limit, unit):
        notes.append(f"limit {limit!r} dropped: not in {cite}")
        limit = ""
    return Part(part_key(volume, label), volume, label, title, limit, doc_no, cite, (), tuple(notes))


def _parts(lines: Sequence[list[str]], anchors: Mapping[str, Unit], *, doc_no: int, problems: list[str]) -> list[Part]:
    out: list[Part] = []
    for f in lines:
        p = _part(f, anchors, doc_no=doc_no, problems=problems)
        if p is not None and any(q.key == p.key for q in out):
            problems.append(f"part {p.key} named twice")
        elif p is not None:
            out.append(p)
    return out


def _criteria(parts: Sequence[Part], scored: Sequence[list[str]], anchors: Mapping[str, Unit], *,
              problems: list[str]) -> list[Part]:
    """The parts with the criteria that score them. A criterion whose part is unknown, or whose points are not in the
    unit it cites, is dropped."""
    by_label = {compact(p.label): p.key for p in parts} | {compact(p.key): p.key for p in parts}
    criteria: dict[str, list[str]] = {}
    for label, criterion, cite in (f[:3] for f in scored):
        cite = unit_id(cite)
        key = by_label.get(compact(label))
        if key is None or cite not in anchors or not checked_limit(criterion, anchors[cite].text):
            problems.append(f"criterion dropped: {label} | {criterion} | {cite}")
            continue
        criteria.setdefault(key, []).append(criterion)
    return [Part(p.key, p.volume, p.label, p.title, p.limit, p.doc_no, p.cite, tuple(criteria.get(p.key, ())), p.problems)
            for p in parts]
