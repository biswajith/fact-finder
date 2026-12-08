"""Current values: one value per key, settled in code from the facts that state it. No model call.

A fact that states a value carries a key (`thing.attribute`) and the value alone, both given by the LABEL call and voted
like the label. The same value is stated in several places and documents, sometimes differently. Here every key gets one
current value:

1. Same or different (`same`). Two values of one key are the same when they clean to the same text, when both hold
   figures and one's figures are all in the other (2024-06-10 is a shorter 2024-06-10 14:00 ET), when their largest
   numbers are equal (95k, 95,000), or when one is given as about a number within 2% of the other's.
2. Which stands (`settle`). The source level ranks them (1 a buyer document, 2 the buyer speaking on a call, 3 our side
   on a call, 4 the team's notes); inside a level the later document wins.
   - A value with a calendar date replaces an estimate or a placeholder of the same key, whatever the levels: "week of
     2024-09-16" replaces "TBD".
   - The buyer against the buyer (levels 1 and 2 holding different figures) needs a person. The document's value stands
     until then.
   - Values without figures that differ (several contacts) are not rivals: they are listed.
3. Several in one document (`overloaded`). When one buyer document (level 1) gives a key two or more values that are not
   the same and that hold figures, the key names several things there (a limit per part): those values are listed
   ("several in one document") and are no rivals. Calls and notes are not covered: a speaker revises a figure. When no
   other claim is left, the key's status is "several" and it has no single value.

The facts are not changed: each stays a record of what its source said. A reader who needs the value reads the key; a
change to the value is one write to the key (the ledger's `set_value`).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from ..domain.facts import Conflict, ConflictOption
from ..domain.records import Rec, flag, is_replaced, items, number, rec_list, strs, text
from ..domain.types import Json
from ..text import values as _values
from ..text.clip import clip
from ..text.months import STEMS
from .conflicts import document_conflict, option

LEVEL = {1: "the buyer's document", 2: "the buyer on a call", 3: "our side on a call", 4: "the team's notes"}

_MONTH = re.compile(r"\b(" + "|".join(STEMS) + r")[a-z]*\b", re.I)
_ABOUT = re.compile(r"\b(about|around|roughly|approximately|approx|nearly|some)\b|~", re.I)
_DATE_KEYS = ("date", "due", "start", "deadline")


@dataclass(frozen=True)
class Claim:
    """One fact's statement of a key's value."""

    value: str
    fact_id: str
    level: int
    issued: str  # the issue date of its document, to rank inside a level
    doc_id: str  # its document, to find a document that gives the key several values
    tentative: bool = False


@dataclass
class _Group:
    """The claims that say the same thing."""

    claims: list[Claim] = field(default_factory=list)
    rank: tuple[int, str] = (0, "")
    level: int = 0
    value: str = ""
    fact_ids: list[str] = field(default_factory=list)
    dated: bool = False
    has_figures: bool = False


def clean(value: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9$%.]+", " ", str(value).lower()).split()).strip(" .")


def figures(value: str) -> set[str]:
    """What a value holds, for comparing two values of one key. A date, a day of a month or a time stands as itself (a
    date also as its day and its year); the loose numbers they are made of are dropped. Without any of those, every
    number stands."""
    got = set(_values(value, generous=True))
    typed = {v for v in got if ":" in v}
    if not typed:
        return got
    out = set(typed)
    for v in typed:
        if v.startswith("date:"):
            out |= {"md:" + v[10:], v[5:9]}
    return out


def same(a: str, b: str) -> bool:
    """Whether two values of one key say the same thing (see the module text)."""
    if clean(a) == clean(b):
        return True
    fa, fb = figures(a), figures(b)
    if not fa or not fb:
        return False
    if fa <= fb or fb <= fa:
        return True
    if any(":" in v for v in fa | fb):
        return False
    try:
        ma, mb = max(float(v) for v in fa), max(float(v) for v in fb)
    except ValueError:
        return False
    return ma == mb or (bool(_ABOUT.search(a) or _ABOUT.search(b)) and abs(ma - mb) <= 0.02 * max(ma, mb))


def dated(value: str) -> bool:
    """The value names a day or a month, not only a span of time or a placeholder."""
    return any(v.startswith(("date:", "md:")) for v in _values(value, generous=True)) or bool(_MONTH.search(value))


def _newest_first(date: str) -> str:
    return "".join(chr(255 - ord(ch)) for ch in date or "")


def title(part: str) -> str:
    return part.replace("-", " ").replace(".", " ").capitalize()


def _rank(c: Claim) -> tuple[int, str]:
    return (c.level, _newest_first(c.issued))


def _groups(claims: Sequence[Claim]) -> list[_Group]:
    """The claims that agree, ranked: the strongest source first. The fullest values go first, so a bare date joins the
    dated time it agrees with, never the other way round."""
    groups: list[_Group] = []
    for c in sorted(claims, key=lambda c: (-len(figures(c.value)), c.level)):
        for g in groups:
            if same(c.value, g.claims[0].value):
                g.claims.append(c)
                break
        else:
            groups.append(_Group([c]))
    for g in groups:
        g.rank = min(_rank(c) for c in g.claims)
        g.level = g.rank[0]
        g.value = min(g.claims, key=lambda c: (_rank(c), -len(c.value))).value
        g.fact_ids = list(dict.fromkeys(c.fact_id for c in g.claims))
        g.dated = any(dated(c.value) for c in g.claims)
        g.has_figures = bool(figures(g.value))
    return sorted(groups, key=lambda g: g.rank)


def _verdict(win: _Group, rest: list[_Group], placeholders: list[_Group]) -> tuple[str, str, str]:
    """(status, reason, why the others do not stand)."""
    if rest:
        if rest[0].level == win.level:
            return "needs_review", f"Two statements from {LEVEL.get(win.level, 'one source')} disagree: a person must choose.", "open"
        if {win.level, rest[0].level} == {1, 2}:
            return ("needs_review", "The buyer said something different on a call than its document says. The document's "
                    "value stands until a person decides.", "open")
        return ("auto_resolved", f"{LEVEL.get(win.level, 'The stronger source').capitalize()} outranks "
                f"{LEVEL.get(rest[0].level, 'the other')}.", "outranked")
    if placeholders:
        return "auto_resolved", f"A stated date replaces the estimate or placeholder ({placeholders[0].value}).", "outranked"
    if all(c.tentative for c in win.claims):
        return "tentative", "Every source gives it as not final.", "outranked"
    return "", "", "outranked"


def settle(key: str, claims: Sequence[Claim]) -> Rec:
    """One key's current value from its claims.

    Returns {key, thing, attribute, value, status, reason, fact_ids, other}. `status` is "" when the sources agree,
    "auto_resolved" when the ranking or a stated date chose, "needs_review" when a person must, "tentative" when every
    source gives the value as not final (and "several" from `values`, see there). `other` lists the values that do not
    stand, each with its facts and `why`: "outranked", "open" (the rival a person must choose against), "placeholder",
    "listed" or (from `values`) "several in one document"."""
    groups = _groups(claims)
    attribute = key.rsplit(".", 1)[-1]
    specific = [g for g in groups if g.dated]
    placeholders = [g for g in groups if not g.dated] if specific and attribute.endswith(_DATE_KEYS) else []
    rivals = [g for g in groups if g not in placeholders]
    win = rivals[0]
    listed = [g for g in rivals[1:] if not (g.has_figures or win.has_figures)]
    rest = [g for g in rivals[1:] if g not in listed]
    status, reason, why = _verdict(win, rest, placeholders)
    other: list[Json] = [{"value": g.value, "fact_ids": [*g.fact_ids], "why": w}
                         for gs, w in ((rest, why), (placeholders, "placeholder"), (listed, "listed")) for g in gs]
    return {"key": key, "thing": title(key.rsplit(".", 1)[0]), "attribute": title(attribute), "value": win.value,
            "status": status, "reason": reason, "fact_ids": [*win.fact_ids], "other": other}


SEVERAL = "several in one document"


def _claims(facts: Sequence[Rec], issued: Mapping[str, str] | None) -> dict[str, list[Claim]]:
    """The claims of every key: facts deleted or replaced by a later document give none."""
    when = issued or {}
    claims: dict[str, list[Claim]] = {}
    for f in facts:
        if not text(f, "key") or not text(f, "value") or flag(f, "deleted") or is_replaced(f):
            continue
        doc_id = text(f, "doc_id")
        claims.setdefault(text(f, "key"), []).append(Claim(
            text(f, "value"), text(f, "fact_id"), number(f, "level") or 1, when.get(doc_id, ""), doc_id,
            "tentative" in items(f, "flags")))
    return claims


def _overloading(claims: Sequence[Claim]) -> set[str]:
    """The level-1 documents whose claims fall into two or more groups, one of them with figures."""
    by_doc: dict[str, list[Claim]] = {}
    for c in claims:
        if c.level == 1:
            by_doc.setdefault(c.doc_id, []).append(c)
    return {d for d, cs in by_doc.items() if len(gs := _groups(cs)) >= 2 and any(g.has_figures for g in gs)}


def overloaded(facts: Sequence[Rec]) -> dict[str, set[str]]:
    """For each key, the documents that overload it (see the module text); keys no document overloads are left out."""
    return {k: docs for k, cs in _claims(facts, None).items() if (docs := _overloading(cs))}


def _settle_key(key: str, claims: Sequence[Claim]) -> Rec:
    """`settle`, after the claims of a document that overloads the key are taken out and listed."""
    docs = _overloading(claims)
    if not docs:
        return settle(key, claims)
    several: list[Json] = [{"value": g.value, "fact_ids": [*g.fact_ids], "why": SEVERAL}
                           for d in sorted(docs) for g in _groups([c for c in claims if c.doc_id == d])]
    left = [c for c in claims if c.doc_id not in docs]
    if left:
        got = settle(key, left)
        return {**got, "other": [*rec_list(got.get("other")), *several]}
    return {"key": key, "thing": title(key.rsplit(".", 1)[0]), "attribute": title(key.rsplit(".", 1)[-1]), "value": "",
            "status": "several", "reason": "One buyer document gives several values: the key names several things there.",
            "fact_ids": [], "other": several}


def values(facts: Sequence[Rec], issued: Mapping[str, str] | None = None) -> list[Rec]:
    """The current value of every key the facts carry, in key order. `facts` are fact records (those deleted or
    replaced by a later document give no claim); `issued` maps a doc_id to its issue date. The claims of a document that
    overloads a key do not compete: they are listed as "several in one document", and with nothing else left the key's
    status is "several", with no value."""
    claims = _claims(facts, issued)
    return [_settle_key(k, claims[k]) for k in sorted(claims)]


def key_conflict(value: Mapping[str, Json]) -> Conflict | None:
    """The conflict for a key two buyer sources give different values for (`needs_review`, the rival "open"); None for
    any other value. Choosing an option sets the key's value (a `set_value` change); asking the buyer changes nothing."""
    rival = next((o for o in rec_list(value.get("other")) if o.get("why") == "open"), None)
    if text(value, "status") != "needs_review" or rival is None:
        return None
    key, now, then = text(value, "key"), text(value, "value"), text(rival, "value")
    ids = [*strs(value, "fact_ids"), *strs(rival, "fact_ids")]
    what = f"{text(value, 'thing')} {text(value, 'attribute')}".lower()
    options: list[ConflictOption] = [
        option(f"The value is {v}", f"{label}: {v}", [{"op": "set_value", "key": key, "value": v, "kind": "decision"}])
        for v, label in ((now, "The document's value stands"), (then, "The other statement holds"))
    ]
    return document_conflict(
        "key", f"key {key}", "", fact_ids=ids, title=f"Two values for {what}: {clip(now, 40)} or {clip(then, 40)}",
        description=f"{text(value, 'reason')} The buyer's sources give {clip(now, 60)} and {clip(then, 60)} for the {what}.",
        options=[*options, option("Ask the buyer", question=True)])


def key_conflicts(settled: Sequence[Rec]) -> list[Conflict]:
    """The conflicts of every value that needs a person to choose."""
    return [c for v in settled if (c := key_conflict(v)) is not None]
