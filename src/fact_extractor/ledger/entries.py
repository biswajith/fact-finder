"""The entries of the correction log (`ledger/corrections.jsonl`) and the validation of what the customer sends.

An entry is one line of the append-only log:

    {"id": "c_<8 hex>", "at", "source": ui|chat|document, "op", "fact_id", "fields", "reason", "conflict_id", "target"}

An entry a choice on a conflict made also has `choice` (the `resolve` entry's ID) and, when an agent run wrote it, `run`; a
`resolve` entry has `fields.options` (the picks; `fields.option` is the first, for old readers) and, when it started a
run, `run`.

`op` is one of: `add`, `edit`, `delete`, `undo` (`target` is the entry it cancels), `raise` (a conflict), `resolve`,
`set_value`, `retire` (only as a change of a choice on a team conflict: `target` is the team's `set_value`, which no longer
sets the value, so the value follows the documents again; `fields` are `{key, doc_id, label}` of the document chosen),
`reject_relation`, `ungroup`, and `matrix` (a team decision about the compliance matrix: `fields.what` says which,
`fields.key` names the block or row), and `overview` (a change to the Overview's layout made by the chat or the page: `fields` is
the record `summaries/arrange_ops.py` gives, `{what, card, title, widget_id, before, after}`; it changes no fact or summary, and undoing it
puts the layout back, which the API does, not the ledger). Source `document` marks what the app wrote for a document uploaded after the team's
change (`Ledger.apply_documents`). Entries are never changed or removed, and the log is never re-sorted: its order carries
meaning (a resolve comes before the edits its choice made).
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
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


def tagged(entry: Rec, *, choice: str = "", run: str = "") -> Rec:
    """The entry with `choice` (the ID of the `resolve` entry an answer's change belongs to) and `run` (the ID of the agent run
    that wrote it; a `resolve` entry names the run it started). Each is left out when empty. `bid.team.choice_owners` reads
    them: who owns a change is what it says, never where it sits in the log."""
    if choice:
        entry["choice"] = choice
    if run:
        entry["run"] = run
    return entry


def picks(fields: Mapping[str, Json]) -> list[int]:
    """The options a `resolve` entry chose, in order: `options` (several picks), else `option` (one, the only field old
    entries have); none for an answer in the customer's own words."""
    many = fields.get("options")
    if isinstance(many, list):
        return [i for i in many if isinstance(i, int) and not isinstance(i, bool)]
    one = fields.get("option")
    return [one] if isinstance(one, int) and not isinstance(one, bool) else []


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


OVERVIEW_WHATS = ("hide", "show", "move", "add", "add_library", "edit_prompt", "reset_prompt", "arrange")
OVERVIEW_PROMPT_WHATS = ("edit_prompt", "reset_prompt")  # these carry `prompt: {before, after}`: the card's own wording, "" for the shipped one
ARRANGE_HOWS = ("up", "down", "swapped", "hidden", "shown", "arranged")  # an `arrange` (the page saved a layout) also carries `how` and `layout`
OVERVIEW_SPOT = ("col", "at")


def _spot(raw: Json, name: str) -> Rec:
    """Where a card was or is: a column (0 or 1) and a place in it, or both empty when it is hidden or not on the Overview."""
    if not isinstance(raw, dict) or set(raw) != set(OVERVIEW_SPOT):
        raise BadRequest(f"{name} must be {{col, at}}")
    col, at = raw["col"], raw["at"]
    if col is None and at is None:
        return {"col": None, "at": None}
    if isinstance(col, bool) or isinstance(at, bool) or not isinstance(col, int) or not isinstance(at, int) or col not in (0, 1) or at < 0:
        raise BadRequest(f"{name} must be a column 0 or 1 and a place of 0 or more, or both empty")
    return {"col": col, "at": at}


def clean_overview(fields: Mapping[str, Json]) -> Rec:
    """A change of the Overview layout, checked for shape (what it names is checked by `arrange_ops`)."""
    extra = sorted(set(fields) - {"what", "card", "title", "widget_id", "before", "after", "prompt", "how", "layout"})
    if extra:
        raise BadRequest(f"an overview change has no {', '.join(extra)}")
    what, card = text(fields, "what"), text(fields, "card").strip()
    if what not in OVERVIEW_WHATS:
        raise BadRequest(f"what must be one of {', '.join(OVERVIEW_WHATS)}")
    if not card or not text(fields, "title").strip():
        raise BadRequest("card and title must name the card")
    widget_id = text(fields, "widget_id")
    if widget_id not in ("", card) or (what in ("add", "add_library") and widget_id != card):
        raise BadRequest("widget_id is empty or the card's own ID, and the card's ID for an added widget")
    out: Rec = {"what": what, "card": card, "title": text(fields, "title").strip(), "widget_id": widget_id,
                "before": _spot(fields.get("before"), "before"), "after": _spot(fields.get("after"), "after")}
    return {**out, **_prompt_change(what, fields.get("prompt")), **_arrange_change(what, fields)}


def _layout_side(raw: Json) -> Rec:
    if not isinstance(raw, dict) or set(raw) != {"columns", "hidden"}:
        raise BadRequest("layout.before and layout.after must be {columns, hidden}")
    columns, hidden = raw["columns"], raw["hidden"]
    if not (isinstance(columns, list) and len(columns) == 2 and all(isinstance(c, list) and all(isinstance(k, str) for k in c) for c in columns)
            and isinstance(hidden, list) and all(isinstance(k, str) for k in hidden)):
        raise BadRequest("layout columns are two lists of cards and hidden is a list of cards")
    return {"columns": [list(c) for c in columns if isinstance(c, list)], "hidden": list(hidden)}


def _arrange_change(what: str, fields: Mapping[str, Json]) -> Rec:
    """`how` and `layout: {before, after}` of the page saving a layout; any other change has neither."""
    layout, how = fields.get("layout"), fields.get("how")
    if what != "arrange":
        if layout is not None or how is not None:
            raise BadRequest(f"an overview change of kind {what} has no how or layout")
        return {}
    if how not in ARRANGE_HOWS or not isinstance(layout, dict) or set(layout) != {"before", "after"}:
        raise BadRequest(f"how must be one of {', '.join(ARRANGE_HOWS)}, and layout {{before, after}}")
    return {"how": how, "layout": {"before": _layout_side(layout["before"]), "after": _layout_side(layout["after"])}}


def _prompt_change(what: str, prompt: Json) -> Rec:
    """The `prompt` of a change of a card's question ({before, after}, strings); any other change has none."""
    if what not in OVERVIEW_PROMPT_WHATS:
        if prompt is not None:
            raise BadRequest(f"an overview change of kind {what} has no prompt")
        return {}
    if not isinstance(prompt, dict) or set(prompt) != {"before", "after"} or not all(isinstance(v, str) for v in prompt.values()):
        raise BadRequest("prompt must be {before, after}, each a string, for a change of a card's question")
    return {"prompt": {"before": prompt["before"], "after": prompt["after"]}}


def overview_words(fields: Mapping[str, Json]) -> str:
    """One change of the Overview in words: "Overview: Scoring hidden", "Overview: Key dates moved to the top"."""
    what, title = text(fields, "what"), text(fields, "title")
    if what == "arrange":
        how = text(fields, "how")
        said = {"up": f"{title} moved up", "down": f"{title} moved down", "swapped": f"{title} swapped places", "hidden": f"{title} hidden", "shown": f"{title} shown again"}
        return f"Overview: {said.get(how, 'layout arranged')}"
    if what == "move":
        after = fields.get("after")
        col, at = (after.get("col"), after.get("at")) if isinstance(after, dict) else (None, None)
        where = "to the top" if (col, at) == (0, 0) else f"to place {int(at) + 1} of the {'left' if col == 0 else 'right'} column" \
            if isinstance(col, int) and isinstance(at, int) else "to another place"
        return f"Overview: {title} moved {where}"
    said = {"edit_prompt": f"{title} question changed", "reset_prompt": f"{title} question reset to the shipped one",
            "add": f"card '{title}' added", "add_library": f"library card '{title}' added", "hide": f"{title} hidden"}
    return f"Overview: {said.get(what, f'{title} shown')}"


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


@dataclass(frozen=True)
class Remark:
    """What goes with an answer to a conflict besides the choice: the `reason` and the role the person said they held (`acting_as`)."""

    reason: str = ""
    acting_as: str = ""
