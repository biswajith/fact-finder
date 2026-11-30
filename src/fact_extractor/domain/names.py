"""The names a bid's facts mention, joined across documents, and every fact that names each one.

LABEL gives each unit the names it mentions (extract/label.py); a fact mentions what its units mention. Here code
joins the spellings of one name ("Kevin", "Kevin Osei", "Osei") so that one lookup finds every fact that names a
person, partner, team, system or workstream, from the RFP, a call or the team's notes alike, also where it is named
only in passing. Pure functions of the stored records; no IO, no model.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field

from .records import Rec, strs, text

# words that make a name longer without making it another thing: "billing module" is "billing"
_TAIL = {"module", "modules", "workstream", "team", "department", "dept", "division", "office",
         "inc", "llc", "ltd", "corp", "corporation", "company", "co", "group"}
_FILLER = {"the", "of", "and"}


def mention_key(name: str) -> str:
    """A name as compared: lowercase words, no possessive, punctuation or leading article."""
    words = re.findall(r"[a-z0-9]+", re.sub(r"['’]s\b", "", name.lower()))
    if words and words[0] == "the":
        words = words[1:]
    return " ".join(words)


def _core(name: str) -> str:
    """What a spelling is compared by: without what it adds in brackets (a code, an abbreviation) and without a
    trailing word like "module"."""
    words = mention_key(re.sub(r"\([^)]*\)", " ", name)).split() or mention_key(name).split()
    while len(words) > 1 and words[-1] in _TAIL:
        words = words[:-1]
    return " ".join(words)


@dataclass
class Name:
    name: str  # the fullest spelling
    spellings: list[str] = field(default_factory=list)
    fact_ids: list[str] = field(default_factory=list)

    @property
    def words(self) -> set[str]:
        return {w for s in self.spellings for w in mention_key(s).split()}

    def add(self, spelling: str, fact_id: str) -> None:
        if spelling not in self.spellings:
            self.spellings.append(spelling)
        if len(spelling) > len(self.name):
            self.name = spelling
        if fact_id not in self.fact_ids:
            self.fact_ids.append(fact_id)


def _join(by_core: dict[str, Name], core: str, into_core: str) -> None:
    into, nm = by_core[into_core], by_core.pop(core)
    into.spellings += [s for s in nm.spellings if s not in into.spellings]
    into.fact_ids += [i for i in nm.fact_ids if i not in into.fact_ids]


def _collect(facts: Sequence[Rec]) -> dict[str, Name]:
    by_core: dict[str, Name] = {}
    for f in facts:
        fid = text(f, "fact_id")
        for n in strs(f, "mentions"):
            if mention_key(n):
                by_core.setdefault(_core(n), Name(n)).add(n, fid)
    return by_core


def _join_bracketed(by_core: dict[str, Name]) -> None:
    """A short name in brackets is another spelling of the name before it: "Acme Research Group (Acme)"."""
    for core in list(by_core):
        nm = by_core.get(core)
        shorts = [x for sp in (nm.spellings if nm else []) for x in re.findall(r"\(([^)]*)\)", sp)]
        for alias in (_core(x) for x in shorts):
            if alias in by_core and alias != core:
                _join(by_core, alias, core)


def _join_single_words(by_core: dict[str, Name]) -> None:
    """A single word joins a longer name only when it is written as a name (capitalised): "Smith", not "payroll",
    and only when it is a word of exactly one longer name."""
    single = [c for c in by_core if " " not in c and any(s[:1].isupper() for s in by_core[c].spellings)]
    for word in single:
        longer = [c for c in by_core if " " in c and word in c.split()]
        if len(longer) == 1:
            _join(by_core, word, longer[0])


def names(facts: Sequence[Rec]) -> list[Name]:
    """Every name the facts mention, most mentioned first. Spellings are one name when they are the same words
    (ignoring case, punctuation, a leading "the" and a trailing word like "module" or "team"), or when one is a
    single word that is a word of exactly one longer name (a first name or surname, a short name of a firm), written
    with a capital. A single word shared by several longer names stays a name of its own."""
    by_core = _collect(facts)
    _join_bracketed(by_core)
    _join_single_words(by_core)
    return sorted(by_core.values(), key=lambda n: (-len(n.fact_ids), n.name.lower()))


def find(all_names: Sequence[Name], query: str) -> list[Name]:
    """The names a query means: those holding every word of it, the closest first; with none, those holding most of
    its words."""
    q = set(mention_key(query).split()) - _FILLER
    if not q:
        return []
    exact = [n for n in all_names if q <= n.words]
    if exact:
        return sorted(exact, key=lambda n: (len(n.words - q), -len(n.fact_ids)))
    hit = Counter({i: len(q & n.words) for i, n in enumerate(all_names) if q & n.words})
    best = max(hit.values(), default=0)
    return [all_names[i] for i, c in hit.items() if c == best and c * 2 >= len(q)]


def about(facts: Sequence[Rec], query: str) -> tuple[list[Name], list[Rec], list[Rec]]:
    """The names `query` means, the facts that name them, and one step further: the other facts that state a value
    under a key one of those facts states (the same date, count or amount, from another source)."""
    found = find(names(facts), query)
    ids = list(dict.fromkeys(i for n in found for i in n.fact_ids))
    by_id = {text(f, "fact_id"): f for f in facts}
    named = [by_id[i] for i in ids if i in by_id]
    keys = {text(f, "key") for f in named if text(f, "key")}
    near = [f for f in facts if text(f, "key") in keys and text(f, "fact_id") not in set(ids)]
    return found, named, near
