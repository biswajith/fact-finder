"""STATE: one plain statement per unit. The task text, the parse, and the rules that decide whether a fact shows
the statement or the source's own words.

A line is `ID|statement|IDs`: the model names, after the statement, the other units it took a figure, a name or a
condition from (the last field is empty or missing when it took none). A statement is shown when every figure in it
is in the fact's units, their section headings or the units it names, and it drops no qualifier and no list item.
A named unit the document does not have refuses the statement. Otherwise the fact shows the source's words, so a bid
manager never reads a rule without its exception, or a list short of an item. Code never looks at a neighbouring
unit the model did not name.
"""

from __future__ import annotations

import functools
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import NamedTuple

from ..playbooks import Playbook
from ..text.templates import fill, load
from ..text import STOP, missing_values, words
from .label import NOTHING

_MARKUP = re.compile(r"\*\*|__|`")
# Words that change what a rule means without a figure: an exception, a rule that holds either way, a
# preference rather than a duty, an optional item. A statement that drops one the source has misstates the rule.
_QUALIFIERS = {
    "an exception": re.compile(r"\bunless\b|\bexcept\b|\bexcepting\b|\bother than\b", re.I),
    "'regardless'": re.compile(r"\bregardless\b|\birrespective\b|\bwhether or not\b", re.I),
    "a preference": re.compile(r"\bprefer\w*|\bideal\w*", re.I),
    "'optional'": re.compile(r"\boptional\w*|\bif applicable\b|\bif any\b", re.I),
}
_MARKER = re.compile(r"(?:(?<=\s)|^)\(?([a-zA-Z]|\d{1,2})[.)]\s+(?=[A-Z])")


_TASK = load("fact_extractor.extract", "prompts/state-task.md", slots=("count", "ids", "noun", "nothing"))


def state_task(ids: Sequence[str], pb: Playbook) -> str:
    return fill(_TASK, count=str(len(ids)), ids=", ".join(ids), noun=pb.noun, nothing=NOTHING)


# --- parsing ------------------------------------------------------------------------------


def _fields(rest: str) -> tuple[str, list[str]]:
    """The statement and the unit IDs named after it, from what follows the unit's ID on a line. A line
    `ID|statement` or `ID|statement|` names nothing."""
    statement, _, named = rest.partition("|")
    ids: list[str] = []
    for piece in named.split(","):
        piece = piece.strip().strip("[]").strip()
        if piece and piece not in ids:
            ids.append(piece)
    return statement.strip(), ids


def stated_ids(text: str, ids: Sequence[str]) -> set[str]:
    """The units a STATE answer has a line for, "no point" lines included."""
    want = set(ids)
    out = set()
    for line in text.splitlines():
        uid, sep, rest = line.partition("|")
        uid = uid.strip().strip("[]")
        if sep and uid in want and _fields(rest)[0]:
            out.add(uid)
    return out


def covered(text: str, ids: Sequence[str]) -> int:
    return len(stated_ids(text, ids))


@functools.cache
def _leaked_label(codes: tuple[str, ...]) -> re.Pattern[str]:
    names = "|".join(re.escape(c) for c in sorted(codes, key=len, reverse=True))
    return re.compile(rf"^(?:{names})(?:\s*[,+]\s*[A-Za-z-]+)*\s*:\s+(?=[A-Z0-9\"“($£€])")


class Parsed(NamedTuple):
    """What a STATE answer says: the statement of each unit that has one, and, for the statements that name
    units, the IDs they name in the order written (not checked: the parse only knows its own batch)."""

    statements: dict[str, str]
    named: dict[str, tuple[str, ...]]


def parse_statements(text: str, ids: Sequence[str], pb: Playbook) -> Parsed:
    """The statement of each unit that has one, and the units it names. One of the playbook's codes written in
    front of it ("X: The City may...") is dropped: the label comes from the votes, never from here."""
    want = set(ids)
    leaked = _leaked_label(tuple(pb.codes))
    statements: dict[str, str] = {}
    named: dict[str, tuple[str, ...]] = {}
    for line in text.splitlines():
        uid, sep, rest = line.partition("|")
        uid = uid.strip().strip("[]")
        raw, used = _fields(rest)
        statement = leaked.sub("", raw)
        if sep and uid in want and statement and statement != NOTHING:
            statements[uid] = " ".join(statement.split())
            if used:
                named[uid] = tuple(used)
    return Parsed(statements, named)


# --- the statement of a fact ----------------------------------------------------------------


def says(text: str, other: str) -> bool:
    """Whether `text` already says `other`: most of other's content words are in it."""
    want = {w for w in words(other) if w not in STOP}
    return not want or len(want & set(words(text))) >= 0.6 * len(want)


def combined(unit_ids: Sequence[str], statements: Mapping[str, str]) -> str:
    """One statement for every unit of the fact. A continuation unit has its own statement, asked to state the
    whole point it makes with the unit before: when the text so far already says it, it adds nothing; when it
    says what the text so far says, and more, it replaces it; otherwise it is added. So a fact made of several
    units never shows the point of its first unit alone."""
    text = ""
    for u in unit_ids:
        s = statements.get(u)
        if not s:
            continue
        if not text:
            text = s
        elif says(text, s):
            continue
        elif says(s, text):
            text = s
        else:
            text = f"{text} {s}"
    return text


def list_items(text: str) -> list[str]:
    """The items of a list the text enumerates in order (1. 2. 3., a) b) c), (A) (B)), each without its
    marker; empty when it enumerates fewer than two. Markers out of sequence ("U.S. Bank") are not items."""
    cuts: list[re.Match[str]] = []
    want: str | None = None
    for m in _MARKER.finditer(text):
        k = m.group(1)
        if want is None and k in ("1", "a", "A"):
            cuts, want = [m], k
        elif want is not None and k == want:
            cuts.append(m)
        else:
            continue
        want = str(int(k) + 1) if k.isdigit() else chr(ord(k) + 1)
    if len(cuts) < 2:
        return []
    ends = [m.start() for m in cuts[1:]] + [len(text)]
    return [text[m.end():e].strip() for m, e in zip(cuts, ends)]


def dropped(statement: str, source: str) -> list[str]:
    """What a statement leaves out of its source that the figure check cannot see: a qualifier the source
    has, or an item of a list the source enumerates that the statement mostly does not say. Empty when it
    keeps them all."""
    out = [name for name, rx in _QUALIFIERS.items() if rx.search(source) and not rx.search(statement)]
    said = set(words(statement))
    for item in list_items(source):
        want = {w for w in words(item) if w not in STOP and len(w) > 2}
        if len(want) >= 2 and len(want & said) < 0.4 * len(want):
            out.append(f"list item: {item[:60]}")
    return out


@dataclass(frozen=True)
class Stated:
    """The text of one fact. `uses` are the units the shown statement took something from, in document order (only
    when `text_from` is "model"). `refused` is why a statement written for the fact was not shown ("" when it was
    shown, or when the main unit had no statement)."""

    text: str
    text_from: str  # "model" or "rfp"
    uses: tuple[str, ...] = ()
    refused: str = ""


def _plain(figures: Iterable[str]) -> str:
    return ", ".join(sorted(f.split(":", 1)[1] if f.startswith(("date:", "time:", "md:")) else f for f in figures))


def fact_text(main: str, unit_ids: Sequence[str], statements: Mapping[str, str], *, texts: Mapping[str, str],
              sections: Mapping[str, str], named: Mapping[str, Sequence[str]] | None = None) -> Stated:
    """The fact's text, where it came from, and the units it uses. The statement of all its units when every
    figure in it is in the fact's units, their section headings or the units its statements name (`named`), and
    it drops no qualifier or list item of the fact's own units; else the source's words, without markdown
    emphasis (the citation keeps the words as written), and the reason. A named unit the document does not have
    (`texts` holds every unit) refuses the statement: no ID is dropped or repaired. A fact whose main unit has no
    statement keeps the source's words, so a continuation never stands for the whole fact."""
    source = _MARKUP.sub("", " ".join(texts[i] for i in unit_ids))
    statement = combined(unit_ids, statements) if statements.get(main) else ""
    if not statement:
        return Stated(source, "rfp")
    own = set(unit_ids)
    used = {u for i in unit_ids for u in (named or {}).get(i, ()) if statements.get(i)} - own
    unknown = sorted(u for u in used if u not in texts)
    if unknown:
        return Stated(source, "rfp", refused=f"names a unit the document does not have: {', '.join(unknown)}")
    order = {u: n for n, u in enumerate(texts)}
    uses = tuple(sorted(used, key=order.__getitem__))
    figures_from = [texts[i] for i in unit_ids] + [sections[i] for i in unit_ids] + [texts[u] for u in uses]
    if missing := missing_values(statement, figures_from):
        where = "its units or the units it names" if uses else "its units"
        return Stated(source, "rfp", refused=f"figure not in {where}: {_plain(missing)}")
    if gone := dropped(statement, source):
        return Stated(source, "rfp", refused=f"drops {', '.join(gone)}")
    return Stated(statement, "model", uses)
