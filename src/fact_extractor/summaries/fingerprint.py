"""What a section was written from: its facts, the bid team's changes to them, and the fingerprint that says either changed.

The fingerprint hashes every fact the section is written from (ID, category, flags, text, resolution) and the change
entries, so a changed, deleted or added fact, a value set, a choice on a conflict, or the undo of one makes it stale.
The changes are read from the change log (the ledger): a value the team set (`set_value`; while a document read after it
is weighed against it, still the team's, "under review"), a team value a document's choice retired (`retire`: the value is
the documents' again, set by that document), and a choice the team made on a conflict. Each is a numbered entry C1, C2,
... in time order that a summary row can cite like a fact.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass, replace

from ..domain.records import Rec, recs, strs, sub, text
from ..domain.types import Json
from ..domain.words import option_effect
from ..ledger import State
from ..ledger.changed import changed_since
from ..text import clip


def one_line(s: str) -> str:
    """A text for a line of `|`-separated fields: one line, no `|`."""
    return " ".join(s.replace("|", "/").split())


@dataclass(frozen=True)
class Change:
    """One thing the bid team changed that a section's facts are about."""

    id: str  # C1, C2, ... in time order
    kind: str  # "value" (a value set) or "conflict" (a choice on a conflict)
    ref: str  # the key of the value, or the ID of the conflict
    title: str  # what it is about: "Award date", or the conflict's title
    now: str  # the value now, or the choice made
    was: str  # the value it replaced ("" for a conflict)
    fact_ids: tuple[str, ...]  # the section's facts it is about (those that state the replaced value, or the conflict's)
    at: str  # when, as the log has it
    reason: str
    conflict: str = ""  # a value: the title of the conflict whose choice set or retired it
    document: str = ""  # a team value a document's choice retired: the document's label (the value is now the documents')

    @property
    def by(self) -> str:
        who = self.document or "the bid team"
        return ("set" if self.kind == "value" else "decided") + f" by {who}" + (f" {self.at[:10]}" if self.at else "")

    @property
    def label(self) -> str:
        """The short line a reader sees under a row that cites it: "Award date: 2027-01-08 → 2027-01-02"."""
        if self.kind == "value":
            return f"{self.title}: {one_line(self.was)} → {one_line(self.now)}" if self.was else f"{self.title}: set to {one_line(self.now)}"
        return f"{self.title}: chose {clip(one_line(self.now), 60)}"

    def sources(self) -> list[str]:
        """What a row that cites this change may take its figures from: the new value or the choice, and the reason."""
        return [s for s in (self.now, self.reason) if s]

    def as_row(self) -> Rec:
        """What a stored row keeps of the changes it cites."""
        return {"kind": self.kind, "ref": self.ref, "label": self.label}

    def key(self) -> list[Json]:
        base: list[Json] = [self.id, self.kind, self.ref, self.title, self.now, self.was, [*self.fact_ids], self.at, self.reason,
                            self.conflict]
        return [*base, self.document] if self.document else base  # a change not made by a document keeps its old fingerprint


@dataclass(frozen=True)
class _Log:
    """What the values are read against: the live entries by ID, their place in the log, the conflicts by ID."""

    live: dict[str, Rec]
    place: dict[str, int]
    conflicts: dict[str, Rec]

    @classmethod
    def of(cls, state: State) -> _Log:
        live = {text(e, "id"): e for e in state.live}
        return cls(live, {i: n for n, i in enumerate(live)}, {text(c, "id"): c for c in state.conflicts})

    def title(self, cid: str) -> str:
        return text(self.conflicts.get(cid, {}), "title").strip()


def _name(v: Rec) -> str:
    return f"{text(v, 'thing')} {text(v, 'attribute').lower()}".strip() or text(v, "key")


def _under_review(v: Rec, log: _Log) -> str:
    """For a value under review: "under review against <document>" (the label its team conflict's choice would retire by)."""
    if text(v, "status") != "under_review":
        return ""
    opts = recs(log.conflicts.get(text(v, "review"), {}), "options")
    change = next(iter(recs(opts[0], "changes")), {}) if opts else {}
    return f"under review against {text(change, 'label') or 'a document'}"


def _retired(v: Rec, facts: Sequence[Rec], log: _Log) -> list[tuple[Change, str, int]]:
    """The team values a choice retired, that a fact of the section states: now the documents' value, set by the document."""
    stating = tuple(text(f, "fact_id") for f in facts if text(f, "key") == text(v, "key"))
    out: list[tuple[Change, str, int]] = []
    for item in recs(v, "earlier"):
        r = next((e for e in log.live.values() if e.get("op") == "retire" and text(e, "target") == text(item, "entry_id")), None)
        if not stating or not text(item, "retired_by") or r is None:
            continue
        cid, reason = text(r, "conflict_id"), text(r, "reason")
        out.append((Change("", "value", text(v, "key"), _name(v), text(v, "value") or "several values", text(item, "value"),
                           stating, text(r, "at"), "" if reason == log.title(cid) else reason, log.title(cid),
                           text(item, "retired_by")), cid, log.place.get(text(r, "id"), 0)))
    return out


def _values(state: State, facts: Sequence[Rec]) -> list[tuple[Change, str, int]]:
    """The keyed values the team set that a fact of the section states differently (a value under review against a
    document still reads as the team's, and says so), and the team values a document's choice retired; each with the ID
    of the conflict whose choice set or retired it ("" when it was set on its own) and its place in the log."""
    log = _Log.of(state)
    out: list[tuple[Change, str, int]] = []
    for v in state.values:
        out += _retired(v, facts, log)
        if text(v, "status") not in ("decided", "under_review") or not v.get("entry_id"):
            continue
        stating = [f for f in facts if text(f, "key") == text(v, "key") and text(sub(f, "value_now"), "key") == text(v, "key")]
        if not stating:
            continue
        e = log.live.get(text(v, "entry_id"), {})
        was = next((w for w in dict.fromkeys(text(f, "value") for f in stating) if w), "")
        cid = text(e, "conflict_id")
        said = "" if text(e, "reason") == log.title(cid) else text(e, "reason")
        reason = "; ".join(x for x in (said, _under_review(v, log)) if x)
        out.append((Change("", "value", text(v, "key"), _name(v), text(v, "value"), was, tuple(text(f, "fact_id") for f in stating),
                           text(e, "at"), reason, log.title(cid)), cid, log.place.get(text(v, "entry_id"), 0)))
    return out


def _chosen(c: Rec, r: Rec) -> str:
    """What the team chose on a conflict: the value its option set ("2026-06-30"); else the answer in its words, when those
    words are the choice's own (a typed answer, or an option text no other option shares); else the option's name and what
    it did ("Mark for review: Marks the other fact as unclear."). Why the last: a conflict about one statement quotes that
    statement in every option, and a choice to mark it unclear read as choosing it (Caldera, "proposals are due
    2026-11-20", 2026-12-05)."""
    opts = recs(c, "options")
    n = r.get("option")
    picked = opts[n] if isinstance(n, int) and 0 <= n < len(opts) else {}
    set_to = [text(x, "value") for x in recs(picked, "changes") if x.get("op") == "set_value" and text(x, "value")]
    if len(set_to) == 1:
        return set_to[0]
    said = text(r, "text").strip()
    if said and (not picked or [text(o, "text").strip() for o in opts].count(said) <= 1):
        return said
    name = (text(picked, "label") or text(r, "label")).strip()
    return f"{name}: {option_effect(picked)}" if picked else name


def _choices(state: State, ids: set[str], skip: set[str]) -> list[tuple[Change, int]]:
    """The resolved conflicts that touch the section's facts, except the ones in `skip`, each with its place in the log."""
    place = {text(e, "id"): n for n, e in enumerate(state.live)}
    out: list[tuple[Change, int]] = []
    for c in state.conflicts:
        r = sub(c, "resolution")
        choice = _chosen(c, r)
        touched = tuple(i for i in strs(c, "fact_ids") if i in ids)
        if c["status"] != "resolved" or not choice or not text(r, "at") or not touched or text(c, "id") in skip:
            continue  # one a document settled has no `at`: the team did not decide it
        entry = next((e for e in reversed(state.live) if e.get("op") == "resolve" and e.get("conflict_id") == c["id"]), {})
        out.append((Change("", "conflict", text(c, "id"), text(c, "title").strip(), choice, "", touched, text(r, "at"), text(entry, "reason")),
                    place.get(text(entry, "id"), 0)))
    return out


def _about(c: Change, keys_of: dict[str, str]) -> set[str]:
    """The keyed values a change is about: a value's own key, or the keys the conflict's facts state."""
    return {c.ref} if c.kind == "value" else {k for i in c.fact_ids if (k := keys_of.get(i, ""))}


def _newest(found: list[tuple[Change, int]], facts: Sequence[Rec]) -> list[tuple[Change, int]]:
    """The last change in the log wins: of the changes about the same keyed value, only the newest stays. A conflict chosen
    and then the value it set changed again (in the chat, on the Values page) leaves only the later change."""
    keys_of = {text(f, "fact_id"): text(f, "key") for f in facts if text(f, "key")}
    return [x for x in found if not any((y[0].at, y[1]) > (x[0].at, x[1]) and _about(x[0], keys_of) & _about(y[0], keys_of)
                                        for y in found)]


def changes(state: State, facts: Sequence[Rec]) -> list[Change]:
    """What the bid team changed that touches the section's facts, numbered C1.. in time order: a keyed value set
    (with the stated value it replaced) and a resolved conflict's choice. A conflict whose choice set a value is the one
    entry of that value, and of the changes about one value only the newest stays. A change that was undone is not here (`state` holds only the live entries)."""
    values = _values(state, facts)
    found = [(c, n) for c, _, n in values] + _choices(state, {text(f, "fact_id") for f in facts}, {cid for _, cid, _ in values if cid})
    found = _newest(found, facts)
    order = {text(f, "fact_id"): n for n, f in enumerate(facts)}
    found.sort(key=lambda x: (x[0].at, x[1]))  # by time, then by place in the log
    return [replace(c, id=f"C{n}", fact_ids=tuple(sorted(c.fact_ids, key=lambda i: order.get(i, 0)))) for n, (c, _) in enumerate(found, start=1)]


def since(state: State, log: Sequence[Rec], docs: Sequence[Rec], *, at: str, facts: Sequence[Rec]) -> list[Rec]:
    """What changed after `at` (when a section was written) in the facts and keyed values it was written from
    (`ledger.changed.changed_since`): `log` is the ledger's log, `docs` its `document_changes`."""
    return changed_since(state, log, docs, at=at, fact_ids=[text(f, "fact_id") for f in facts],
                         keys=[text(f, "key") for f in facts if text(f, "key")])


def input_hash(facts: Sequence[Rec], changed: Sequence[Change]) -> str:
    """A fingerprint of everything the model is given, so any change to it shows as stale."""
    rows: list[Json] = []
    for f in sorted(facts, key=lambda f: text(f, "fact_id")):  # fact IDs are unique: the order is the IDs'
        flags: list[Json] = [*sorted(strs(f, "flags"))]
        rows.append([text(f, "fact_id"), text(f, "category"), flags, text(f, "text"), f.get("resolution")])
    spoken: list[Json] = [c.key() for c in changed]
    blob: Json = [rows, spoken]
    return hashlib.sha256(json.dumps(blob, sort_keys=True).encode()).hexdigest()[:16]
