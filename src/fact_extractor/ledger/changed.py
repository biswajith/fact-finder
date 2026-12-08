"""What changed after a time in what something was built from. Pure: no file, no model.

Whatever is built from the facts (a summary, an outline, the matrix, a table, a calendar) keeps when it was built and what
it used (`fact_ids`, `keys`). `changed_since` says what changed after that, newest first: the live entries of the log that
touch them (an edit, a delete, a value set or retired, a choice on a conflict with the changes it made) and the documents
read after it that replaced, removed or retired one (`doc_changes`). Times are compared to the second: the log writes
`...Z`, a stored result `...+00:00`.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence

from ..domain.records import Rec, as_list, recs, strs, sub, text
from ..text.clip import clip
from .replay import State, choice_owners

ENTRY_OPS = ("edit", "delete", "set_value", "retire", "resolve")


def _second(at: str) -> str:
    return at[:19]


def _touches(e: Rec, state: State) -> tuple[list[str], list[str]]:
    """The fact IDs and the keys one entry touches (a resolve: its conflict's facts)."""
    op, f = text(e, "op"), sub(e, "fields")
    if op in ("set_value", "retire"):
        return [], [text(f, "key")]
    if op == "resolve":
        return strs(state.conflict(text(e, "conflict_id")) or {}, "fact_ids"), []
    return [text(e, "fact_id")], []


def _entry_title(e: Rec, state: State) -> str:
    op, f = text(e, "op"), sub(e, "fields")
    fact = state.get(text(e, "fact_id")) if e.get("fact_id") else None
    if op == "set_value":
        return f"Set {text(f, 'key')} to {text(f, 'value')}"
    if op == "retire":
        return f"{text(f, 'label') or 'A document'} took over {text(f, 'key')} from the bid team"
    if op == "resolve":
        return f"Chose on: {text(state.conflict(text(e, 'conflict_id')) or {}, 'title')}"
    quoted = clip(text(fact or {}, "text"), 80)
    return f"Deleted “{quoted}”" if op == "delete" else f"Edited “{quoted}”"


def _entries(state: State, log: Sequence[Rec], *, at: str, uses: tuple[set[str], set[str]]) -> list[Rec]:
    """The live entries after `at` that touch the facts or keys; a change a choice made counts as that choice."""
    fact_ids, keys = uses
    owner = choice_owners(log)
    by_id = {text(e, "id"): e for e in state.live}
    out: list[Rec] = []
    for e in state.live:
        if text(e, "op") not in ENTRY_OPS or _second(text(e, "at")) <= _second(at) or owner.get(text(e, "id")) in by_id:
            continue  # a change a live choice made is listed under that choice
        made = [e, *(c for c in state.live if owner.get(text(c, "id")) == text(e, "id"))]
        touched = [_touches(x, state) for x in made]
        fids = [i for t in touched for i in t[0] if i in fact_ids]
        ks = [k for t in touched for k in t[1] if k in keys]
        if fids or ks:
            out.append({"kind": "entry", "id": text(e, "id"), "at": text(e, "at"), "fact_ids": as_list(list(dict.fromkeys(fids))),
                        "keys": as_list(list(dict.fromkeys(ks))), "title": _entry_title(e, state)})
    return out


def _documents(docs: Sequence[Rec], at: str, uses: tuple[set[str], set[str]]) -> list[Rec]:
    """The documents read after `at` that replaced, removed or moved a value of, or retired a team value of, the facts
    or keys."""
    fact_ids, keys = uses
    out: list[Rec] = []
    for d in docs:
        if not text(d, "at") or _second(text(d, "at")) <= _second(at):
            continue
        gone = [text(x, "fact_id") for k in ("replaced", "removed") for x in recs(d, k)]
        moved = [text(x, "key") for x in recs(d, "values")]
        retired = [text(x, "key") for x in recs(d, "corrections") if text(x, "status") == "applied" and text(x, "key")]
        fids = [i for i in gone if i in fact_ids]
        ks = list(dict.fromkeys(k for k in [*moved, *retired] if k in keys))
        if fids or ks:
            out.append({"kind": "document", "id": text(d, "doc_id"), "at": text(d, "at"), "fact_ids": as_list(fids), "keys": as_list(ks),
                        "title": f"{text(d, 'label')} changed what this was built from"})
    return out


def changed_since(state: State, log: Sequence[Rec], docs: Sequence[Rec], *, at: str,
                  fact_ids: Collection[str] = (), keys: Collection[str] = ()) -> list[Rec]:
    """What changed after `at` in anything built from these facts or keys: live log entries (edit, delete, set_value,
    retire, resolve and its changes) touching them, and documents read after `at` (`doc_changes` entries) that replaced,
    removed or retired one. Each item: {kind: "entry"|"document", id, at, fact_ids, keys, title}. Newest first."""
    uses = (set(fact_ids), set(keys))
    found = [*_entries(state, log, at=at, uses=uses), *_documents(docs, at, uses)]
    return sorted(found, key=lambda x: _second(text(x, "at")), reverse=True)


__all__ = ["changed_since"]
