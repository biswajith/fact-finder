"""Team corrections against the documents read after them (DECISIONS 7.5, 2026-12-07). Pure: no file, no model.

A team correction is one of two things: the newest live `set_value` of a key from the chat or the screen (a value
correction; a choice on a key conflict writes one too), or the newest live `edit` of a fact from the chat or the screen
that no choice on a conflict made (a text correction).

A document added to the bid after a correction (`manifest.added_times`) that would overwrite it opens one conflict of
origin `team` for each (correction, document), with "Use the document", "Keep ours" and "Ask the buyer". It would overwrite
a value when its current facts give the key another value, none gives the team's, and it is part of what the documents
settle (it wins, or the documents disagree or it gives the key several values: then it always asks); it would overwrite an
edit when the ladder's outcome for its statement is to replace the fact (`ladder.Applied.held`). A document added before
the correction is never weighed against it: the team corrected knowing it.

Who wins without asking is the upload date's to say (`verdict`; the owner's rule of 2026-12-09: the last discovered fact wins): a document uploaded after the correction wins,
once (`Ledger.apply_documents`); otherwise the team's value stays, under review, until a person chooses. "Use the document"
retires the team's value (a `retire` change: the value follows the documents again) or marks the edited fact replaced.
When the documents give the key more than one value, it reads "Use the documents": no one document's value is offered,
since retiring sets none; their own conflict stays open to choose between them. Nothing is dropped: the team's entry
stays live in the log.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from ..domain.facts import Conflict, ConflictOption
from ..domain.ledger import live_entries
from ..domain.records import Rec, flag, is_replaced, rec_list, recs, strs, sub, text
from ..domain.types import Json
from ..text.clip import clip
from . import keys
from .conflicts import document_conflict, option, replace_change
from .labels import name_of
from .manifest import BidDocument, valid_date

TEAM_SOURCES = ("chat", "ui")  # who corrects: the chat or a person on the screen
PREFIX = "team "  # a team conflict's reason is this and the ID of the correction's entry
WHO = {"chat": "the chat", "ui": "you"}
DOCUMENTS = "the documents"  # what retired the team's value when the documents give the key more than one value
KEEP = 1  # the index of "Keep ours" among a team conflict's options
CHOICE_OPS = ("add", "edit", "delete", "set_value", "retire")  # what a choice on a conflict, or the run it started, writes

Verdict = Literal["document", "ask"]


# --- the log --------------------------------------------------------------------------------------


def choice_owners(log: Sequence[Rec]) -> dict[str, str]:
    """The adds, edits, deletes, set values and retires that an answer to a conflict made, each with the ID of the `resolve`
    entry that owns it: the one its `choice` tag names, or else the one whose `run` is the entry's `run`. Log order decides
    nothing: a late entry tagged with an old answer's ID belongs to that answer, never to a newer one. An entry with
    neither tag is no answer's (an edit or a fact of the team's own)."""
    by_run = {text(e, "run"): text(e, "id") for e in log if e.get("op") == "resolve" and text(e, "run")}
    owners: dict[str, str] = {}
    for e in log:
        if e.get("op") not in CHOICE_OPS:
            continue
        owner = text(e, "choice") or by_run.get(text(e, "run"), "")
        if owner:
            owners[text(e, "id")] = owner
    return owners


def in_force(log: Sequence[Rec]) -> list[Rec]:
    """The live entries of the log, without the changes of a choice that is no longer live."""
    live = live_entries(list(log))
    live_ids = {text(e, "id") for e in live}
    orphans = {change for change, choice in choice_owners(log).items() if choice not in live_ids}
    return [e for e in live if text(e, "id") not in orphans]


@dataclass(frozen=True)
class Corrections:
    """The team's corrections in force: the newest of each key and of each fact."""

    values: dict[str, Rec]  # key -> the newest live team `set_value` of it
    edits: dict[str, Rec]  # fact_id -> the newest live team `edit` of it


def corrections(live: Sequence[Rec]) -> Corrections:
    """The team corrections among the live entries (`in_force`), oldest to newest."""
    values: dict[str, Rec] = {}
    edits: dict[str, Rec] = {}
    for e in live:
        if e.get("source") not in TEAM_SOURCES:
            continue
        if e.get("op") == "set_value":
            values[text(sub(e, "fields"), "key")] = e
        elif e.get("op") == "edit" and not e.get("conflict_id") and text(e, "fact_id"):
            edits[text(e, "fact_id")] = e
    return Corrections(values, edits)


def retired(live: Sequence[Rec]) -> dict[str, list[Rec]]:
    """The live `retire` entries, by the ID of the team entry each retires."""
    out: dict[str, list[Rec]] = {}
    for e in live:
        if e.get("op") == "retire":
            out.setdefault(text(e, "target"), []).append(e)
    return out


def entry_of(conflict: Mapping[str, Json]) -> str:
    """The ID of the correction a team conflict is about."""
    return str(conflict.get("reason") or "").removeprefix(PREFIX)


def in_view(conflict: Mapping[str, Json], live: Sequence[Rec]) -> bool:
    """Whether a team conflict still stands: its correction is live and still the newest of its key or fact, and no choice
    on another conflict retired it (then the documents decide among themselves)."""
    eid, fixes = entry_of(conflict), corrections(live)
    if not any(text(e, "id") == eid for e in [*fixes.values.values(), *fixes.edits.values()]):
        return False
    by = retired(live).get(eid, [])
    return not by or any(text(r, "conflict_id") == text(conflict, "id") for r in by)


# --- the rule -------------------------------------------------------------------------------------


def verdict(entry_at: str, uploaded_at: str, *, issue_date: str | None = None, disputed: bool = False) -> Verdict:
    """Who wins between a correction made at `entry_at` and a document uploaded at `uploaded_at`, without asking: "document"
    when it was uploaded after the correction (the last discovered fact wins; the owner's rule of 2026-12-09, and the
    Changes page can undo the choice); "ask" when it was not, or always when the documents disagree among themselves or the
    document gives the key several values. A document with no upload time kept falls back to its issue date: a later day
    than the correction."""
    if disputed or not entry_at:
        return "ask"
    if uploaded_at:
        return "document" if uploaded_at > entry_at else "ask"
    return "document" if valid_date(issue_date or "") and (issue_date or "") > entry_at[:10] else "ask"


def newer(added: Mapping[str, str], doc_id: str, at: str) -> bool:
    """Whether the document was added to the bid after `at`; a document with no time kept is never."""
    when = added.get(doc_id, "")
    return bool(when) and bool(at) and when > at


def replacer(fact: Mapping[str, Json], by_id: Mapping[str, Rec]) -> str:
    """The document whose statement replaced the fact: the replacing fact's, else the one that removed it; "" if none."""
    by = by_id.get(text(fact, "replaced_by")) if text(fact, "replaced_by") else None
    if by is not None:
        return text(by, "doc_id")
    removes = (r for r in recs(fact, "relations") if text(r, "kind") == "REMOVES" and not r.get("rejected")
               and text(sub(r, "to"), "fact_id") == text(fact, "fact_id"))
    return next((text(sub(r, "from"), "doc_id") for r in removes), "")


@dataclass(frozen=True)
class _Docs:
    """The documents, as the rule reads them."""

    by_id: dict[str, BidDocument]
    order: dict[str, int]  # issue order
    added: Mapping[str, str]

    @classmethod
    def of(cls, docs: Sequence[BidDocument], added: Mapping[str, str]) -> _Docs:
        return cls({d.doc_id: d for d in docs}, {d.doc_id: i for i, d in enumerate(docs)}, added)

    def label(self, doc_id: str) -> str:
        d = self.by_id.get(doc_id)
        return name_of(d) if d is not None else doc_id

    def issued(self) -> dict[str, str]:
        return {d: doc.issue_date or "" for d, doc in self.by_id.items()}

    def later(self, doc_id: str, than: str) -> bool:
        return doc_id in self.order and than in self.order and self.order[doc_id] > self.order[than]


def _closable(d_facts: Sequence[Rec], doc_id: str, *, by_id: Mapping[str, Rec], docs: _Docs) -> bool:
    """Every fact of the document on the key was replaced by a later document: its conflict stays, closed by that one."""
    return all(is_replaced(f) and docs.later(replacer(f, by_id), doc_id) for f in d_facts)


def disputed(value: Mapping[str, Json], ids: set[str]) -> bool:
    """The documents disagree on the key and the document is in it, or the document gives the key several values."""
    rivals = {i for o in rec_list(value.get("other")) if o.get("why") == "open" for i in strs(o, "fact_ids")}
    several = {i for o in rec_list(value.get("other")) if o.get("why") == keys.SEVERAL for i in strs(o, "fact_ids")}
    in_dispute = text(value, "status") == "needs_review" and bool(ids & (set(strs(value, "fact_ids")) | rivals))
    return in_dispute or bool(ids & several)


def _overwrites(team: str, value: Mapping[str, Json], current: Sequence[Rec]) -> bool:
    """The document's current facts give the key another value than the team's, none gives the team's, and it is part of
    what the documents settle."""
    if not current or any(keys.same(text(f, "value"), team) for f in current):
        return False
    ids = {text(f, "fact_id") for f in current}
    return bool(ids & set(strs(value, "fact_ids"))) or disputed(value, ids)


# --- value corrections ----------------------------------------------------------------------------


@dataclass(frozen=True)
class _Value:
    """One value correction weighed against one document."""

    entry: Rec
    value: Rec  # the key as the documents settle it (`keys.values`)
    doc_id: str
    facts: list[Rec]  # the document's facts that give the key a value, replaced ones too


def _key_facts(facts: Sequence[Rec], key: str) -> dict[str, list[Rec]]:
    out: dict[str, list[Rec]] = {}
    for f in facts:
        if text(f, "key") == key and text(f, "value") and not flag(f, "deleted"):
            out.setdefault(text(f, "doc_id"), []).append(f)
    return out


def _weighed(e: Rec, value: Rec, facts: Sequence[Rec], *, docs: _Docs, by_id: Mapping[str, Rec],
             retires: Sequence[Rec]) -> list[_Value]:
    """The documents a value correction is weighed against. Once retired, only the documents whose choice retired it: the
    documents decide among themselves after that."""
    by_doc = _key_facts(facts, text(value, "key"))
    if retires:
        chosen = dict.fromkeys(text(sub(r, "fields"), "doc_id") for r in retires)
        return [_Value(e, value, d, by_doc[d]) for d in chosen if d in by_doc]
    team = text(sub(e, "fields"), "value")
    out = []
    for d in sorted(by_doc, key=lambda x: docs.order.get(x, 0)):
        current = [f for f in by_doc[d] if not is_replaced(f)]
        if not newer(docs.added, d, text(e, "at")) or any(keys.same(text(f, "value"), team) for f in by_doc[d]):
            continue
        if _overwrites(team, value, current) or (not current and _closable(by_doc[d], d, by_id=by_id, docs=docs)):
            out.append(_Value(e, value, d, by_doc[d]))
    return out


def _distinct(values: Sequence[str]) -> list[str]:
    out: list[str] = []
    for v in values:
        if not any(keys.same(v, w) for w in out):
            out.append(v)
    return out


def _split_values(w: _Value) -> list[str]:
    """The values the documents give the key when they disagree among themselves or the document gives it several."""
    ids = {text(f, "fact_id") for f in w.facts}
    out = [text(w.value, "value")] if text(w.value, "status") == "needs_review" and text(w.value, "value") else []
    out += [text(o, "value") for o in rec_list(w.value.get("other"))
            if o.get("why") == "open" or (o.get("why") == keys.SEVERAL and ids & set(strs(o, "fact_ids")))]
    return _distinct(out)


def _use_documents(w: _Value, change: Rec) -> ConflictOption:
    """Row 11: the documents give the key more than one value, so no one document's value is offered. Choosing retires the
    team's value (by "the documents", not one of them): the value follows the documents, whose own conflict stays open to
    choose between them, or which list them as several values."""
    values = " or ".join(clip(v, 60) for v in _split_values(w))
    then = ("Their own conflict stays open to choose between them." if text(w.value, "status") == "needs_review"
            else "The value follows the documents, which list them as several values.")
    return option("Use the documents", f"The documents give more than one value: {values}. {then}",
                  [{**change, "label": DOCUMENTS}])


def _about(e: Rec, when: Verdict, uploaded_at: str) -> str:
    """Who made the correction, when and why; and, when the document wins by date, why."""
    said = f" ({e['reason']})" if text(e, "reason") else ""
    out = f"{WHO.get(text(e, 'source'), 'the bid team').capitalize()} made the change on {text(e, 'at')[:10]}{said}."
    if when == "document":
        out += f" Uploaded {uploaded_at[:10]}, after the bid team's change on {text(e, 'at')[:10]}: the document's value applies."
    return out


def _value_conflict(w: _Value, docs: _Docs) -> Conflict:
    key, team = text(w.value, "key"), text(sub(w.entry, "fields"), "value")
    current = [f for f in w.facts if not is_replaced(f)] or w.facts
    ids = {text(f, "fact_id") for f in current}
    wins = bool(ids & set(strs(w.value, "fact_ids"))) and bool(text(w.value, "value"))
    theirs = text(w.value, "value") if wins else " or ".join(_distinct([text(f, "value") for f in current]))
    split = disputed(w.value, {text(f, "fact_id") for f in w.facts if not is_replaced(f)})
    doc, label = docs.by_id.get(w.doc_id), docs.label(w.doc_id)
    up = docs.added.get(w.doc_id, "")
    when = verdict(text(w.entry, "at"), up, issue_date=doc.issue_date if doc else None, disputed=split)
    what = f"{text(w.value, 'thing')} {text(w.value, 'attribute')}".lower()
    change: Rec = {"op": "retire", "target": text(w.entry, "id"), "key": key, "doc_id": w.doc_id, "label": label}
    use = _use_documents(w, change) if split else option("Use the document", theirs, [change])
    options = [use, option("Keep ours", team), option("Ask the buyer", question=True)]
    return document_conflict(
        "team", PREFIX + text(w.entry, "id"), w.doc_id, fact_ids=[text(f, "fact_id") for f in w.facts],
        title=f"{label} gives {what} as {clip(theirs, 60)}; the bid team set {clip(team, 60)}",
        description=f"{label} gives the {what} as {clip(theirs, 120)}; the bid team set {clip(team, 120)}. "
                    + _about(w.entry, when, up),
        options=options)


def value_conflicts(facts: Sequence[Rec], live: Sequence[Rec], docs: Sequence[BidDocument], *,
                    added: Mapping[str, str]) -> list[Conflict]:
    """One conflict for each (value correction, document added after it that would overwrite it). `facts` are the built
    facts, `live` the log entries in force (`in_force`), `docs` the documents in issue order, `added` when each was added."""
    ctx = _Docs.of(docs, added)
    by_id = {text(f, "fact_id"): f for f in facts}
    settled = {text(v, "key"): v for v in keys.values(facts, ctx.issued())}
    gone = retired(live)
    out: list[Conflict] = []
    for key, e in corrections(live).values.items():
        if key in settled:
            for w in _weighed(e, settled[key], facts, docs=ctx, by_id=by_id, retires=gone.get(text(e, "id"), [])):
                out.append(_value_conflict(w, ctx))
    return out


# --- text corrections -----------------------------------------------------------------------------


def _edit_conflict(fact: Rec, st: Rec, e: Rec, *, docs: _Docs) -> Conflict:
    doc, label = docs.by_id.get(text(st, "doc_id")), docs.label(text(st, "doc_id"))
    ours = text(sub(e, "fields"), "text") or text(fact, "text")
    up = docs.added.get(text(st, "doc_id"), "")
    when = verdict(text(e, "at"), up, issue_date=doc.issue_date if doc else None)
    ids = [text(fact, "fact_id"), *([text(st, "fact_id")] if text(st, "fact_id") else [])]
    return document_conflict(
        "team", PREFIX + text(e, "id"), text(st, "doc_id"), fact_ids=ids,
        title=f"{label} replaces a fact the bid team edited: {clip(ours)}",
        description=f"{label} says \"{clip(text(st, 'text'), 120)}\", which replaces a fact the bid team edited to "
                    f"\"{clip(ours, 120)}\". " + _about(e, when, up),
        options=[option("Use the document", clip(text(st, "text")), [replace_change(fact)]), option("Keep ours", clip(ours)),
                 option("Ask the buyer", question=True)])


def edit_conflicts(held: Sequence[tuple[Rec, Rec]], edits: Mapping[str, Rec], docs: Sequence[BidDocument], *,
                   added: Mapping[str, str]) -> list[Conflict]:
    """One conflict for each (edited fact, statement of a document added after the edit that replaces it). `held` are the
    ladder's (`Applied.held`); `edits` the newest team edit of each fact."""
    ctx = _Docs.of(docs, added)
    out: list[Conflict] = []
    for fact, st in held:
        e = edits.get(text(fact, "fact_id"))
        if e is not None and newer(added, text(st, "doc_id"), text(e, "at")):
            out.append(_edit_conflict(fact, st, e, docs=ctx))
    return out


def known(held: Sequence[tuple[Rec, Rec]], edits: Mapping[str, Rec], added: Mapping[str, str]) -> list[tuple[Rec, Rec]]:
    """The held pairs whose document was not added after the edit: the team edited knowing it, so it replaces as usual."""
    return [(f, st) for f, st in held
            if not ((e := edits.get(text(f, "fact_id"))) is not None and newer(added, text(st, "doc_id"), text(e, "at")))]


# --- the choice the date makes --------------------------------------------------------------------


def by_date(conflict: Mapping[str, Json], entry: Rec, facts: Sequence[Rec], *, docs: Sequence[BidDocument],
            added: Mapping[str, str]) -> bool:
    """Whether the document of an open team conflict wins without asking (`verdict`): `entry` is the correction, `facts`
    the built facts, `added` when each document was uploaded (`manifest.added_times`)."""
    doc = next((d for d in docs if d.doc_id == text(conflict, "doc_id")), None)
    if doc is None:
        return False
    split = False
    if entry.get("op") == "set_value":
        key = text(sub(entry, "fields"), "key")
        value = next((v for v in keys.values(facts, _Docs.of(docs, {}).issued()) if text(v, "key") == key), {})
        own = {text(f, "fact_id") for f in facts if text(f, "doc_id") == doc.doc_id and not is_replaced(f)}
        split = disputed(value, own & set(strs(conflict, "fact_ids")))
    return verdict(text(entry, "at"), added.get(doc.doc_id, ""), issue_date=doc.issue_date, disputed=split) == "document"


__all__ = ["DOCUMENTS", "KEEP", "Corrections", "PREFIX", "TEAM_SOURCES", "by_date", "choice_owners", "corrections", "disputed", "edit_conflicts",
           "entry_of", "in_force", "in_view", "known", "newer", "replacer", "retired", "value_conflicts", "verdict"]
