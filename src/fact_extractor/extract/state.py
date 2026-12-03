"""STATE: one plain statement per unit. The task text, the parse, and the rules that decide whether a fact shows
the statement or the source's own words.

A statement is shown when every figure in it is in the fact's units and it drops no qualifier and no list item.
Otherwise the fact shows the source's words, so a bid manager never reads a rule without its exception, or a
list short of an item.
"""

from __future__ import annotations

import functools
import re
from collections.abc import Mapping, Sequence

from ..playbooks import Playbook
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


def state_task(ids: Sequence[str], pb: Playbook) -> str:
    noun = pb.noun
    return f"""TASK STATE
Write exactly one line for each of these {len(ids)} units, in this order:
{", ".join(ids)}

Line format: ID|statement
The statement says the unit's point in plain words, under 30 words, for a reader who will not see {noun}. Say what {noun} says, no more: keep who must act, how binding it is (must, should, may), and its conditions. Name the form, the number, the deadline, the person. Copy numbers, amounts, and units exactly. Write dates as YYYY-MM-DD, with the time and time zone if {noun} gives them. Start a requirement with what the bidder must do. A statement is a sentence only: no category code, no flag, and never the | character.
If the unit only continues or qualifies the unit before it, state the whole point the two make together.
If the unit states no point, write: ID|{NOTHING}
After the last line write: END|number of lines"""


# --- parsing ------------------------------------------------------------------------------


def stated_ids(text: str, ids: Sequence[str]) -> set[str]:
    """The units a STATE answer has a line for, "no point" lines included."""
    want = set(ids)
    out = set()
    for line in text.splitlines():
        uid, sep, rest = line.partition("|")
        uid = uid.strip().strip("[]")
        if sep and uid in want and rest.strip().rstrip("|").strip():
            out.add(uid)
    return out


def covered(text: str, ids: Sequence[str]) -> int:
    return len(stated_ids(text, ids))


@functools.cache
def _leaked_label(codes: tuple[str, ...]) -> re.Pattern[str]:
    names = "|".join(re.escape(c) for c in sorted(codes, key=len, reverse=True))
    return re.compile(rf"^(?:{names})(?:\s*[,+]\s*[A-Za-z-]+)*\s*:\s+(?=[A-Z0-9\"“($£€])")


def parse_statements(text: str, ids: Sequence[str], pb: Playbook) -> dict[str, str]:
    """The statement of each unit that has one. One of the playbook's codes written in front of it ("X: The
    City may...") is dropped: the label comes from the votes, never from here."""
    want = set(ids)
    leaked = _leaked_label(tuple(pb.codes))
    out: dict[str, str] = {}
    for line in text.splitlines():
        uid, sep, rest = line.partition("|")
        uid = uid.strip().strip("[]")
        statement = leaked.sub("", rest.strip().rstrip("|").strip())
        if sep and uid in want and statement and statement != NOTHING:
            out[uid] = " ".join(statement.split())
    return out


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


def fact_text(main: str, unit_ids: Sequence[str], statements: Mapping[str, str], *, texts: Mapping[str, str],
              sections: Mapping[str, str]) -> tuple[str, str]:
    """The fact's text and where it came from: ("model" or "rfp"). The statement of all its units when every
    figure in it is in the fact's units (or their section headings) and it drops no qualifier or list item;
    else the source's words, without markdown emphasis (the citation keeps the words as written). A fact whose
    main unit has no statement keeps the source's words, so a continuation never stands for the whole fact."""
    source = _MARKUP.sub("", " ".join(texts[i] for i in unit_ids))
    statement = combined(unit_ids, statements) if statements.get(main) else ""
    if statement:
        figures_from = [texts[i] for i in unit_ids] + [sections[i] for i in unit_ids]
        if not missing_values(statement, figures_from) and not dropped(statement, source):
            return statement, "model"
    return source, "rfp"
