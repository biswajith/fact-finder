"""The entries of the correction log (`ledger/corrections.jsonl`) and the validation of what the customer sends.

An entry is one line of the append-only log:

    {"id": "c_<8 hex>", "at", "source": ui|chat|document, "op", "fact_id", "fields", "reason", "conflict_id", "target"}

`op` is one of: `add`, `edit`, `delete`, `undo` (`target` is the entry it cancels), `raise` (a conflict), `resolve`,
`set_value`, `retire` (only as a change of a choice on a team conflict: `target` is the team's `set_value`, which no longer
sets the value, so the value follows the documents again; `fields` are `{key, doc_id, label}` of the document chosen),
`reject_relation`, `ungroup`, and `matrix` (a team decision about the compliance matrix: `fields.what` says which,
`fields.key` names the block or row). Source `document` marks what the app wrote for a document issued after the team's
change (`Ledger.apply_documents`). Entries are never changed or removed, and the log is never re-sorted: its order carries
meaning (a resolve comes before the edits its choice made).
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from datetime import datetime, timezone

from ..domain.categories import CATEGORIES, FLAGS
from ..domain.records import Rec, rec_list, text
from ..domain.types import Json
from .errors import BadRequest

EDITABLE = ("text", "category", "flags", "note")
SOURCES = ("chat", "ui", "document")
VALUE_KINDS = ("correction", "update", "decision")


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_id(prefix: str, hex_len: int = 8) -> str:
    return f"{prefix}{uuid.uuid4().hex[:hex_len]}"


def make(op: str, source: str, *, fact_id: str | None = None, fields: Mapping[str, Json] | None = None, reason: str = "",
         conflict_id: str | None = None, target: str | None = None) -> Rec:
    """One log entry, with a fresh ID and the time now (looked up in this module, so tests can freeze both)."""
    if source not in SOURCES:
        raise BadRequest("source must be chat or ui")
    return {"id": new_id("c_"), "at": now(), "source": source, "op": op, "fact_id": fact_id, "fields": dict(fields or {}),
            "reason": reason, "conflict_id": conflict_id, "target": target}


def _text_field(value: Json) -> str:
    if not isinstance(value, str) or not value.strip():
        raise BadRequest("text must not be empty")
    return value.strip()


def _category(value: Json) -> str:
    if not isinstance(value, str) or value not in CATEGORIES:
        raise BadRequest(f"category must be one of {', '.join(CATEGORIES)}")
    return value


def _flags(value: Json) -> list[Json]:
    if not isinstance(value, list) or any(f not in FLAGS for f in value):
        raise BadRequest(f"flags must be a list of: {', '.join(FLAGS)}")
    return list(dict.fromkeys(value))


def _note(value: Json) -> str:
    if not isinstance(value, str):
        raise BadRequest("note must be text")
    return value.strip()


def clean_fields(fields: Mapping[str, Json], require_text: bool = False) -> Rec:
    """Validate and normalise the fields of an edit or add. Unknown keys and bad values are a 400."""
    out: Rec = {}
    for key, value in fields.items():
        if key == "text":
            out["text"] = _text_field(value)
        elif key == "category":
            out["category"] = _category(value)
        elif key == "flags":
            out["flags"] = _flags(value)
        elif key == "note":
            out["note"] = _note(value)
        else:
            raise BadRequest(f"cannot change '{key}'; allowed: {', '.join(EDITABLE)}")
    if require_text and "text" not in out:
        raise BadRequest("text must not be empty")
    return out


MATRIX_DECISIONS = {
    "block": "Placed a block",  # fields.targets: where the block is answered (confirms or moves the proposal)
    "row": "Placed a row",  # fields.targets: where one row is answered
    "exclude": "Marked not a requirement",
    "include": "Marked a requirement again",
    "answer": "Answered a row",  # fields.answer, fields.comment
}


def clean_matrix(fields: Mapping[str, Json]) -> Rec:
    """A matrix decision, checked for shape; what it names is checked by the matrix service."""
    what, key = text(fields, "what"), text(fields, "key").strip()
    if what not in MATRIX_DECISIONS:
        raise BadRequest(f"what must be one of {', '.join(MATRIX_DECISIONS)}")
    if not key:
        raise BadRequest("key must name a block or a row")
    out: Rec = {"what": what, "key": key}
    for name in ("answer", "comment", "label"):
        value = fields.get(name)
        if isinstance(value, str):
            out[name] = value.strip()
    targets = fields.get("targets")
    if targets is not None:
        if not isinstance(targets, list) or not all(isinstance(t, str) and t.strip() for t in targets):
            raise BadRequest("targets must be a list of places")
        out["targets"] = list(dict.fromkeys(t.strip() for t in targets if isinstance(t, str)))
    return out


def _known_fields(change: Json) -> None:
    """The fields of an edit change are the editable ones; any other key is refused, not dropped."""
    fields = change.get("fields") if isinstance(change, dict) and change.get("op") == "edit" else None
    extra = sorted(set(fields) - set(EDITABLE)) if isinstance(fields, dict) else []
    if extra:
        raise BadRequest(f"fields may contain {', '.join(EDITABLE)}; not {', '.join(extra)}")


def clean_option(raw: Json) -> tuple[Rec, list[str]]:
    """One option of a raised conflict, validated: its label, text, citation and changes, and the fact IDs its changes
    name (which the caller checks exist)."""
    if not isinstance(raw, dict) or not text(raw, "label").strip():
        raise BadRequest("every option needs a label")
    changes: list[Json] = []
    named: list[str] = []
    for ch in rec_list(raw.get("changes")) if isinstance(raw.get("changes"), list) else []:
        if ch.get("op") not in ("edit", "delete"):
            raise BadRequest("a change must be an edit or a delete")
        raw_fields = ch.get("fields")
        _known_fields(ch)
        fields = clean_fields(raw_fields) if ch["op"] == "edit" and isinstance(raw_fields, dict) else {}
        if ch["op"] == "edit" and not fields:
            raise BadRequest("an edit change needs fields")
        named.append(text(ch, "fact_id"))
        changes.append({"op": ch["op"], "fact_id": ch.get("fact_id"), "fields": fields})
    opt: Rec = {"label": text(raw, "label").strip(), "text": text(raw, "text"), "citation": raw.get("citation"), "changes": changes}
    return opt, named
