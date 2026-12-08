"""The priority ladder: what a relation may do to a fact. Pure code: no model, no file.

Levels: 1 buyer documents, 2 the buyer on a call, 3 our side on a call, 4 deal notes. The rule: a fact from a lower level
(a bigger number) never changes a fact from a higher one, and below level 1 nothing replaces anything automatically: two
disagreeing statements are both kept and the user decides. Between level-1 documents the later issue wins, unless the
buyer's stated order of precedence (confirmed by the user, a list of document IDs, highest first) says otherwise. Two
level-1 documents issued together (the same issue date and number) that disagree are a conflict, never a replacement.

`apply` takes the facts of every document in issue order and the stored `relations.json` of each, and returns the facts
with `relations`, `replaced_by`, the flag `replaced` and `stale` filled in, and the conflicts to raise for the documents.
Relations are applied in issue order, not in the order the documents were loaded, so addendum 3 loaded before addendum 2
still applies after it. A fact's text is never changed.
"""

from __future__ import annotations

import copy
import dataclasses
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field

from .. import playbooks
from ..domain import ids as _ids
from ..domain.facts import Conflict
from ..domain.records import Rec, add_flag, is_q, is_replaced, number, rec_list, text
from ..text.clip import clip
from .conflicts import breach_relation_id, document_conflict, option, replace_change
from . import keys, levels
from .labels import name_of
from .manifest import BidDocument

CHANGING = ("REPLACES", "REMOVES", "DISAGREES")  # the kinds that may mark a fact replaced
SETTLING = ("REPLACES", "REMOVES", "CONFIRMS")  # what a later buyer document does that settles a conflict
STALE = "section partly replaced"
NOT_RESTATED = "not restated in"  # a keyed fact's `stale` starts with this: a later document replaced its place but gave the key no value


@dataclass
class Applied:
    facts: list[Rec] = field(default_factory=list)
    conflicts: list[Conflict] = field(default_factory=list)  # document conflicts, in the order they were found
    held: list[tuple[Rec, Rec]] = field(default_factory=list)  # (a fact the team edited, the statement that replaces it)


def outcome(new_level: int, old_level: int, later: bool, *, precedence_says_old: bool | None = None,
            together: bool = False, disagrees: bool = False) -> str:
    """What a statement that changes or disagrees does to an existing fact.

    - "conflict": the new statement is level 2 to 4; or it is level 1 and only disagrees (`disagrees`, kind DISAGREES)
      with a lower-level fact, which says nothing changed: what was said on a call or written in the notes stays in
      view against the buyer's document. Both are kept; the user decides.
    - "q-fact": both are level 1 and were issued together (`together`): a contradiction, no winner.
    - "keep-old": both are level 1 and the order of precedence puts the old one first, or the new one is not the later
      issue; or the new one is level 1 and the old one is not later than it.
    - "replace": both are level 1 and the new one is later or the order of precedence puts it first (`precedence_says_old`
      is False; None means the order says nothing); or a level-1 statement changes a lower-level fact.
    """
    if new_level >= 2 or (old_level >= 2 and disagrees):
        return "conflict"
    if old_level >= 2:
        return "replace" if later else "keep-old"
    if together:
        return "q-fact"
    if precedence_says_old is not None:
        return "keep-old" if precedence_says_old else "replace"
    return "replace" if later else "keep-old"


def says_old(precedence: Sequence[str] | None, old_doc: str, new_doc: str) -> bool | None:
    """Whether the buyer's order of precedence puts the old document first; None when it names neither."""
    if precedence and old_doc in precedence and new_doc in precedence:
        return list(precedence).index(old_doc) < list(precedence).index(new_doc)
    return None


class Index:
    """What `apply` reads: facts by ID and by unit, the units of each document in order."""

    def __init__(self, docs: Sequence[BidDocument], facts: Mapping[str, list[Rec]], units: Mapping[str, list[Rec]]) -> None:
        self.docs = {d.doc_id: d for d in docs}
        self.pos = {d.doc_id: i for i, d in enumerate(docs)}
        self.units = units
        self.by_unit: dict[tuple[str, str], list[Rec]] = {}
        self.order: dict[str, dict[str, int]] = {d: {text(u, "id"): i for i, u in enumerate(us)} for d, us in units.items()}
        for doc_id, fs in facts.items():
            for f in fs:
                if is_q(f):  # a contradiction cites units; it does not own them
                    continue
                for i, c in enumerate(rec_list(f.get("citations"))):
                    row = self.by_unit.setdefault((doc_id, text(c, "id")), [])
                    row.insert(0, f) if i == 0 else row.append(f)  # the fact coded from the unit comes first

    def _row(self, doc_id: str, unit: str) -> Rec | None:
        i = self.order.get(doc_id, {}).get(unit)
        return self.units[doc_id][i] if i is not None else None

    def name(self, doc_id: str) -> str:
        """What a person reads for the document: its label."""
        d = self.docs.get(doc_id)
        return name_of(d) if d is not None else doc_id

    def kind_of(self, doc_id: str, unit: str) -> str:
        return text(self._row(doc_id, unit) or {}, "kind")

    def unit_text(self, doc_id: str, unit: str) -> str:
        return text(self._row(doc_id, unit) or {}, "text")

    def section(self, doc_id: str, unit: str) -> tuple[str, set[str]] | None:
        """The heading a unit sits under (itself, for a heading) and the units from it to the next heading."""
        us = self.units.get(doc_id) or []
        i = self.order.get(doc_id, {}).get(unit)
        if i is None:
            return None
        start = next((j for j in range(i, -1, -1) if us[j].get("kind") == "heading"), None)
        if start is None:
            return None
        end = next((j for j in range(start + 1, len(us)) if us[j].get("kind") == "heading"), len(us))
        return text(us[start], "id"), {text(u, "id") for u in us[start:end]}

    def facts_in(self, doc_id: str, ids: set[str]) -> list[Rec]:
        seen: set[str] = set()
        out: list[Rec] = []
        for uid in sorted(ids, key=lambda u: self.order[doc_id].get(u, 0)):
            for f in self.by_unit.get((doc_id, uid), []):
                cites = rec_list(f.get("citations"))
                if text(f, "fact_id") not in seen and cites and text(cites[0], "id") == uid:  # by main unit
                    seen.add(text(f, "fact_id"))
                    out.append(f)
        return out

    def level_of_unit(self, doc_id: str, unit: str, from_fact: Rec | None) -> int:
        if from_fact is not None and from_fact.get("level"):
            return number(from_fact, "level")
        try:
            pb = playbooks.load(self.docs[doc_id].playbook)
        except (KeyError, ValueError):
            return 1
        return levels.level_of(pb, [text(self._row(doc_id, unit) or {}, "side")])[0]

    def together(self, a: str, b: str) -> bool:
        x, y = self.docs.get(a), self.docs.get(b)
        return bool(x and y and (x.issue_date, x.issue_number) == (y.issue_date, y.issue_number))


@dataclass(frozen=True)
class _Statement:
    """The unit of a later document that carries a relation, and what is known of it."""

    doc_id: str
    unit: str
    kind: str
    fact: Rec | None  # the fact coded from the unit, when there is one
    level: int
    text: str
    targets: int  # how many units the row points at: two or more stand for a section, like a heading


def _mark(target: Rec, by: Rec | None, kind: str) -> None:
    if text(target, "stale").startswith(NOT_RESTATED):  # a statement that does restate it now replaces it
        target["stale"] = ""
    add_flag(target, "replaced")
    target["replaced_by"] = text(by, "fact_id") if by is not None and kind != "REMOVES" else ""


def _link(entry: Rec, *ends: Rec | None) -> None:
    """Record the relation on the facts at both ends."""
    for end in ends:
        if end is None:
            continue
        have = end.get("relations")
        if not isinstance(have, list):
            have = end["relations"] = []
        have.append(copy.deepcopy(entry))


@dataclass(frozen=True)
class _Rules:
    """What the relations are applied under."""

    relations: Mapping[str, Rec]
    rejected: Collection[str]
    precedence: Sequence[str] | None
    units: Mapping[str, list[Rec]]
    edited: Mapping[str, Rec]


@dataclass(frozen=True)
class _Target:
    """The unit of an earlier document a relation points at."""

    doc: str
    unit: str
    heading: bool


class _Run:
    """One application of the stored relations, in issue order."""

    def __init__(self, docs: Sequence[BidDocument], facts_by_doc: Mapping[str, list[Rec]], rules: _Rules) -> None:
        self.docs, self.rules = docs, rules
        self.facts = {d: copy.deepcopy(fs) for d, fs in facts_by_doc.items()}
        self.ix = Index(docs, self.facts, rules.units)
        self.conflicts: dict[str, Conflict] = {}
        self.partial: list[tuple[str, set[str]]] = []  # (document, units of a section) with a unit replaced
        self.overloaded = keys.overloaded([f for fs in self.facts.values() for f in fs])  # before any relation
        self.held: list[tuple[Rec, Rec]] = []

    def run(self) -> Applied:
        for doc in self.docs:
            rel = self.rules.relations.get(doc.doc_id) or {}
            held = {text(h, "unit") for h in rec_list(rel.get("held_refs"))}
            for row in rec_list(rel.get("units")):
                self._row(doc.doc_id, row, held)
        for tdoc, section in self.partial:  # some of a section changed, its heading did not
            for f in self.ix.facts_in(tdoc, section):
                if not is_replaced(f) and not text(f, "stale").startswith(NOT_RESTATED):  # the sharper mark stays
                    f["stale"] = STALE
        return Applied([f for fs in self.facts.values() for f in fs], list(self.conflicts.values()), self.held)

    def _raise(self, c: Conflict) -> None:
        self.conflicts.setdefault(c.id, c)

    def _row(self, doc_id: str, row: Rec, held: set[str]) -> None:
        kind, unit = text(row, "kind"), text(row, "unit")
        if kind in ("", "NONE") and not rec_list(row.get("breaks")):
            return
        mains = self.ix.by_unit.get((doc_id, unit), [])
        fact = mains[0] if mains else None
        said = self.ix.unit_text(doc_id, unit) or text(fact or {}, "source_text")
        targets = rec_list(row.get("targets"))
        st = _Statement(doc_id, unit, kind, fact, self.ix.level_of_unit(doc_id, unit, fact), said, len(targets))
        if not targets and kind in ("REPLACES", "REMOVES") and unit not in held and fact is not None:
            self._unfound(st)
        for t in targets:
            self._target(st, text(t, "doc_id"), text(t, "unit"))
        for t in rec_list(row.get("breaks")):
            self._breaks(st, text(t, "doc_id"), text(t, "unit"))

    def _breaks(self, st: _Statement, tdoc: str, tunit: str) -> None:
        """A unit that would do what an earlier rule forbids: always a conflict, whatever the levels, and nothing is
        replaced. Recorded on both facts as DISAGREES: its relation ID is the DISAGREES ID of the two units, the one the
        user can reject."""
        if tdoc not in self.facts:
            return
        said = dataclasses.replace(st, kind="DISAGREES")
        if breach_relation_id((said.doc_id, said.unit), (tdoc, tunit)) in self.rules.rejected:
            return
        for rule in self._reached(said, _Target(tdoc, tunit, False)):
            rule_text, sdoc, tname = clip(text(rule, "text")), self.ix.name(st.doc_id), self.ix.name(tdoc)
            plan = [replace_change(st.fact)] if st.fact else []
            self._raise(document_conflict(
                "ladder", "breaks a rule", st.doc_id, fact_ids=self._ids(st, rule), title=f"{sdoc} plan \"{clip(st.text, 80)}\" breaks a rule of {tname}: {clip(text(rule, 'text'), 80)}",
                description=f"{sdoc} says \"{clip(st.text, 120)}\"; {tname} says \"{clip(text(rule, 'text'), 120)}\".",
                options=[option("Follow the rule (mark the plan replaced)", rule_text, plan),
                         option("It does not break the rule", clip(st.text)),
                         option("Ask the buyer", question=True)]))

    def _unfound(self, st: _Statement) -> None:
        fid = text(st.fact or {}, "fact_id")
        self._raise(document_conflict(
            "ladder", "unfound target", st.doc_id, fact_ids=[fid], title=f"Target not found: {clip(st.text)}",
            description=f"{self.ix.name(st.doc_id)} changes something, but no earlier part could be found for \"{clip(st.text, 120)}\". Nothing was applied.",
            options=[option("Nothing to change", "The earlier text is not in the bid."), option("Ask the buyer", question=True)]))

    def _reached(self, st: _Statement, t: _Target) -> list[Rec]:
        """The facts a relation reaches, and the relation recorded on them and on the fact it comes from: a heading
        reaches every fact up to the next heading."""
        rid = _ids.relation_id((st.doc_id, st.unit), st.kind, (t.doc, t.unit))
        sec = self.ix.section(t.doc, t.unit) if t.heading else None
        targets = self.ix.facts_in(t.doc, sec[1]) if sec else self.ix.by_unit.get((t.doc, t.unit), [])[:1]
        ends: list[Rec | None] = [*targets] if targets else [None]
        for tf in ends:
            entry: Rec = {
                "id": rid, "kind": st.kind,
                "from": {"doc_id": st.doc_id, "unit": st.unit, "fact_id": text(st.fact or {}, "fact_id")},
                "to": {"doc_id": t.doc, "unit": t.unit, "fact_id": text(tf or {}, "fact_id")}, "rejected": False}
            _link(entry, st.fact, tf)
        return targets

    def _target(self, st: _Statement, tdoc: str, tunit: str) -> None:
        if tdoc not in self.facts:
            return
        if _ids.relation_id((st.doc_id, st.unit), st.kind, (tdoc, tunit)) in self.rules.rejected:
            return
        t = _Target(tdoc, tunit, self.ix.kind_of(tdoc, tunit) == "heading")
        targets = self._reached(st, t)
        if not targets:
            return
        if st.level == 1 and st.kind in SETTLING:
            self._close(st, targets)
        if st.kind in CHANGING:
            for tf in targets:
                if tf is not st.fact:
                    self._changes(st, tf, t)

    def _close(self, st: _Statement, targets: list[Rec]) -> None:
        """A later buyer document that replaces, removes or confirms the buyer's fact settles an open conflict about it."""
        for cid, c in list(self.conflicts.items()):
            if (c.reason == "levels disagree" and not c.closed_by and self.ix.pos[c.doc_id] < self.ix.pos[st.doc_id]
                    and any(text(tf, "fact_id") in c.fact_ids for tf in targets)):
                self.conflicts[cid] = dataclasses.replace(c, closed_by=st.doc_id)

    def _changes(self, st: _Statement, tf: Rec, t: _Target) -> None:
        old_level = number(tf, "level") or 1
        o = outcome(st.level, old_level, self.ix.pos[st.doc_id] > self.ix.pos[t.doc],
                    precedence_says_old=says_old(self.rules.precedence, t.doc, st.doc_id),
                    together=st.level == 1 and old_level == 1 and self.ix.together(st.doc_id, t.doc),
                    disagrees=st.kind == "DISAGREES")
        if o == "replace":
            self._replace(st, tf, t)
        elif o == "keep-old":
            if st.fact is not None:  # the order of precedence puts the earlier document first
                _mark(st.fact, tf, "REPLACES")
        elif o == "q-fact":
            self._issued_together(st, tf, t.doc)
        else:
            self._levels_disagree(st, tf, t.doc)

    def _ids(self, st: _Statement, tf: Rec) -> list[str]:
        return [text(tf, "fact_id"), *([text(st.fact or {}, "fact_id")] if st.fact else [])]

    def _replace(self, st: _Statement, tf: Rec, t: _Target) -> None:
        if self._keeps_value(st, tf, t):
            # The statement replaces the place the value was in but gives no value for it: keep the value, say so.
            # A fact already replaced stays replaced; a statement that does give the key a value clears this in `_mark`.
            if not is_replaced(tf) and not self._gives_key(st.doc_id, text(tf, "key"), t.doc):
                tf["stale"] = f"{NOT_RESTATED} {self.ix.name(st.doc_id)}"
            return
        if text(tf, "fact_id") in self.rules.edited:  # a team correction: `bid.team` weighs the document against it
            self.held.append((tf, {"doc_id": st.doc_id, "unit": st.unit, "kind": st.kind,
                                   "fact_id": text(st.fact or {}, "fact_id"), "text": st.text}))
            return
        _mark(tf, st.fact, st.kind)
        if not t.heading:
            s = self.ix.section(t.doc, t.unit)
            if s:
                self.partial.append((t.doc, s[1]))

    def _gives_key(self, doc_id: str, key: str, old_doc: str) -> bool:
        """Whether any fact of the document gives the key a value: then it was restated, in another sentence. Not when
        the old fact's document gives the key several values (`keys.overloaded`): the key names several things there,
        so a value elsewhere may be of another one."""
        if old_doc in self.overloaded.get(key, set()):
            return False
        return any(text(f, "key") == key and text(f, "value") for f in self.facts.get(doc_id, []))

    @staticmethod
    def _keeps_value(st: _Statement, tf: Rec, t: _Target) -> bool:
        """Whether a keyed old fact keeps its value: the statement does not restate it. A REPLACES aimed at one plain
        unit applies as the model gave it: the fact is replaced, whatever the statement gives (once replaced, a
        statement with no value leaves the replacer that gave one). Only a sentence that stands for a section (a heading
        target, or a row naming several targets) may keep a value it does not restate: on a plain unit any statement
        fact with a value restates it, whatever its key (keys are voted per fact and can differ for the same thing); on
        a heading only a value under the old fact's own key does. A DISAGREES is judged by that test too."""
        if st.kind == "REMOVES" or not (text(tf, "key") and text(tf, "value")):
            return False
        given = st.fact is not None and bool(text(st.fact, "value"))
        if st.kind == "REPLACES" and not t.heading and st.targets == 1:
            return is_replaced(tf) and not given
        return not (given and (not t.heading or text(st.fact or {}, "key") == text(tf, "key")))

    def _issued_together(self, st: _Statement, tf: Rec, tdoc_id: str) -> None:
        old_text, new_text = clip(text(tf, "text")), clip(st.text)
        tdoc, sdoc = self.ix.name(tdoc_id), self.ix.name(st.doc_id)
        self._raise(document_conflict(
            "ladder", "issued together", st.doc_id, fact_ids=self._ids(st, tf), title=f"{sdoc} and {tdoc} disagree: {old_text}",
            description=f"Both were issued together, so neither replaces the other: \"{clip(st.text, 120)}\" against \"{clip(text(tf, 'text'), 120)}\".",
            options=[option(f"Rely on {tdoc}", old_text, [replace_change(st.fact)] if st.fact else []),
                     option(f"Rely on {sdoc}", new_text, [replace_change(tf)]),
                     option("Ask the buyer", question=True)]))

    def _levels_disagree(self, st: _Statement, tf: Rec, tdoc_id: str) -> None:
        old_text, new_text = clip(text(tf, "text")), clip(st.text)
        tdoc, sdoc = self.ix.name(tdoc_id), self.ix.name(st.doc_id)
        self._raise(document_conflict(
            "ladder", "levels disagree", st.doc_id, fact_ids=self._ids(st, tf), title=f"{sdoc} disagrees with {tdoc}: {old_text}",
            description=f"{sdoc} says \"{clip(st.text, 120)}\"; {tdoc} says \"{clip(text(tf, 'text'), 120)}\". Both are kept until you choose.",
            options=[option(f"Keep the {tdoc} fact", old_text),
                     option(f"Rely on {sdoc} (mark the {tdoc} fact replaced)", new_text, [replace_change(tf)]),
                     option("Ask the buyer", question=True)]))


def apply(docs_in_order: Sequence[BidDocument], facts_by_doc: Mapping[str, list[Rec]], relations_by_doc: Mapping[str, Rec], *,
          rejected: Collection[str] = frozenset(), precedence: Sequence[str] | None = None,
          units_by_doc: Mapping[str, list[Rec]] | None = None, edited: Mapping[str, Rec] | None = None) -> Applied:
    """Apply every document's relations, in the order given, to the facts of the documents before it.

    `docs_in_order` are the manifest's documents in issue order. `units_by_doc` holds each document's units in document
    order, `{id, kind, side, text}`: a heading target reaches the facts from that heading to the next one. `rejected` are
    relation IDs the user rejected: skipped everywhere. `edited` maps the ID of a fact the team edited to the newest such
    edit: a statement that would replace it does not; the pair is kept in `Applied.held` for `bid.team` to weigh (DECISIONS
    7.5). The input is not changed."""
    rules = _Rules(relations_by_doc, rejected, precedence, units_by_doc or {}, edited or {})
    return _Run(docs_in_order, facts_by_doc, rules).run()


def replace_held(fact: Rec, statement: Rec) -> None:
    """Mark a held fact replaced by its statement (`Applied.held`), as `apply` would have: when the team's edit came after
    the document was added, the document is not weighed against it."""
    _mark(fact, {"fact_id": text(statement, "fact_id")} if text(statement, "fact_id") else None, text(statement, "kind"))


__all__ = ["Applied", "CHANGING", "Index", "NOT_RESTATED", "SETTLING", "STALE", "apply", "outcome", "replace_held", "says_old"]
