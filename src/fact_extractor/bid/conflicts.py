"""The one conflict model: every origin builds a `domain.Conflict` here, with its ID rule and options that carry
their changes (docs/rewrite/steps/04-bid-ledger.md).

| origin      | made by                                                      | ID                         |
| check       | the CHECK call in extraction (a Q fact)                      | `q:<fact id>`              |
| xref        | XREF verification (a Q fact)                                 | `q:<fact id>`              |
| relate      | a held reference RELATE found no target for (a Q fact)       | `q:<fact id>`              |
| ladder      | level-1 documents issued together, a lower level that        | `d:` + sha1(facts, reason) |
|             | disagrees, a user-edited fact replaced, an unfound target    |                            |
| pair        | the bid pair check                                           | `d:` + sha1(facts, reason) |
| key         | two buyer values for one key                                 | `d:` + sha1(facts, reason) |
| consistency | the add/edit check (chat or UI)                              | `k_` + 8 hex digits        |
| raised      | the chat agent                                               | `k_` + 8 hex digits        |

An option's changes are ledger changes (`edit`, `delete`, `set_value`). An option whose words promise something carries
the change that does it (DECISIONS 9.14); an option that only keeps things as they are has none.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

from ..domain import ids as _ids
from ..domain.facts import Conflict, ConflictOption, ConflictOrigin
from ..domain.records import Rec, flag, items, number, rec_list, text
from ..domain.types import ConflictId, FactId, Json

ORIGINS: tuple[ConflictOrigin, ...] = ("check", "xref", "relate", "ladder", "pair", "key", "consistency", "raised")
DOCUMENT_ORIGINS: tuple[ConflictOrigin, ...] = ("ladder", "pair", "key")  # derived by the build, with `d:` IDs
KINDS = {"check": "source", "xref": "source", "relate": "source", "ladder": "document", "pair": "document",
         "key": "document", "consistency": "raised", "raised": "raised"}
CUSTOM_LABEL = "Custom answer"


def option(label: str, text: str = "", changes: Sequence[Mapping[str, Json]] = (), *, question: bool = False) -> ConflictOption:
    return ConflictOption(label, tuple(changes), text, None, question)


def flagged(fact: Mapping[str, Json], extra: str) -> list[Json]:
    """The fact's flags with `extra` added once."""
    have = [f for f in items(fact, "flags")]
    return have if extra in have else [*have, extra]


def replace_change(fact: Mapping[str, Json]) -> Rec:
    """An edit that marks `fact` replaced. `add_flag` tells the ledger to add to the flags the fact has when the choice
    is made (the user may have changed them); `fields` is the fallback."""
    return {"op": "edit", "fact_id": text(fact, "fact_id"), "fields": {"flags": flagged(fact, "replaced")}, "add_flag": "replaced"}


def flag_change(fact: Mapping[str, Json], added: str) -> Rec:
    """An edit that adds the flag `added` to `fact`."""
    return {"op": "edit", "fact_id": text(fact, "fact_id"), "fields": {"flags": [*items(fact, "flags"), added]}, "add_flag": added}


def source_id(fact_id: str) -> ConflictId:
    """A contradiction (Q fact) is its own conflict: the ID is the fact's."""
    return ConflictId(f"q:{fact_id}")


def document_conflict(origin: ConflictOrigin, reason: str, doc_id: str, *, fact_ids: Sequence[str], title: str,
                      description: str, options: Sequence[ConflictOption]) -> Conflict:
    """A conflict the build derives between documents. Its ID is fixed by its facts and reason, so a choice the user
    made stays attached to it."""
    if origin not in DOCUMENT_ORIGINS:
        raise ValueError(f"{origin} is not a document conflict")
    return Conflict(_ids.conflict_id(fact_ids, reason), origin, "document", title, tuple(FactId(i) for i in fact_ids),
                    tuple(options), description=description, reason=reason, doc_id=doc_id)


def source_origin(fact: Mapping[str, Json]) -> ConflictOrigin:
    """Who made a contradiction fact: RELATE for a held reference, XREF when only the cross-reference check found it, else the
    CHECK call (a fact both found is CHECK's)."""
    if flag(fact, "from_held"):
        return "relate"
    return "xref" if text(fact, "origin") == "XREF" else "check"


def source_conflict(fact: Mapping[str, Json], linked: Iterable[str]) -> Conflict:
    """The contradiction a Q fact states: one option for each place it cites, none of which changes anything."""
    opts = []
    for c in rec_list(fact.get("citations")):
        cite: Rec = {k: c.get(k) for k in ("id", "page", "page_label", "section")}
        opts.append(ConflictOption(f"Page {text(c, 'page_label')}: {text(c, 'section')}", (), text(c, "text"), cite))
    fid = text(fact, "fact_id")
    return Conflict(source_id(fid), source_origin(fact), "source", text(fact, "text"),
                    (FactId(fid), *(FactId(i) for i in linked)), tuple(opts), description="The document contradicts itself.")


def raised_conflict(origin: ConflictOrigin, conflict_id: str, title: str, *, description: str, fact_ids: Sequence[str],
                    options: Sequence[ConflictOption]) -> Conflict:
    """A conflict the chat agent raised, or the add/edit check did. The ID is the one the log entry gave it."""
    if origin not in ("raised", "consistency"):
        raise ValueError(f"{origin} is not a raised conflict")
    return Conflict(ConflictId(conflict_id), origin, "raised", title, tuple(FactId(i) for i in fact_ids), tuple(options),
                    description=description)


# --- the stored shape (conflicts.json, and the ledger's `raise` entries) ----------------------


def option_json(o: ConflictOption) -> Rec:
    out: Rec = {"label": o.label, "text": o.text, "citation": dict(o.citation) if o.citation is not None else None,
                "changes": [dict(c) for c in o.changes]}
    if o.question:
        out["question"] = True
    return out


def option_from_json(raw: Mapping[str, Json]) -> ConflictOption:
    cite = raw.get("citation")
    return ConflictOption(text(raw, "label"), tuple(rec_list(raw.get("changes"))), text(raw, "text"),
                          cite if isinstance(cite, dict) else None, flag(raw, "question"))


def conflict_json(c: Conflict) -> Rec:
    """`conflicts.json` holds the document conflicts in this shape; the ledger shows every conflict in it."""
    out: Rec = {
        "id": c.id, "origin": c.origin, "kind": c.kind, "title": c.title, "description": c.description,
        "fact_ids": [*c.fact_ids], "options": [option_json(o) for o in c.options], "status": c.status,
        "resolution": None,
    }
    if c.kind == "document":
        out.update(reason=c.reason, doc_id=c.doc_id, closed_by=c.closed_by)
    return out


def document_from_json(raw: Mapping[str, Json]) -> Conflict:
    origin: ConflictOrigin = next((o for o in DOCUMENT_ORIGINS if o == raw.get("origin")), "ladder")
    return Conflict(ConflictId(text(raw, "id")), origin, "document", text(raw, "title"),
                    tuple(FactId(i) for i in items(raw, "fact_ids") if isinstance(i, str)),
                    tuple(option_from_json(o) for o in rec_list(raw.get("options"))), description=text(raw, "description"),
                    reason=text(raw, "reason"), doc_id=text(raw, "doc_id"), closed_by=text(raw, "closed_by"))


def level_number(fact: Mapping[str, Json], default: int = 1) -> int:
    return number(fact, "level") or default
