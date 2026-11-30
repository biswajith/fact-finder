"""LABEL answered as schema-constrained JSON instead of pipe-delimited lines (Config.output == "json", docs/structured-output.md).

The rules text is the one the line format uses; only the part that describes the answer changes. The answer is turned
into the same values the line parsers give (`Label`, `KeyValue`, `Names`), so the vote and everything after it is unchanged.

Two schema shapes, both strict (every property required, no others allowed):
- array:  {"units": [{"id": <enum of this call's IDs>, "label": ..., ...}, ...]}  the model may still skip or repeat a unit;
- object: {"<ID>": {"label": ..., ...}, ...}  one required property per unit, so every unit is answered exactly once.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping, Sequence
from typing import Literal

from ..playbooks import Playbook
from .label import (CONTINUES, NOTHING, KeyValue, Label, Names, _names_of, clean_key, key_rules, label_of, mention_rules)

Shape = Literal["array", "object"]
Entry = Mapping[str, object]


def _unit_properties(pb: Playbook, *, keys: bool) -> dict[str, object]:
    """What the answer holds for one unit. The order is the order the model writes them in."""
    props: dict[str, object] = {
        "label": {"type": "string", "enum": [*pb.codes, CONTINUES, NOTHING]},
        "also": {"type": "string", "enum": [*pb.codes, ""]},
        "flags": {"type": "array", "items": {"type": "string", "enum": list(pb.flags)}},
    }
    if keys:
        props.update({"key": {"type": "string"}, "value": {"type": "string"},
                      "mentions": {"type": "array", "items": {"type": "string"}}})
    return props


def _closed(props: Mapping[str, object]) -> dict[str, object]:
    return {"type": "object", "properties": dict(props), "required": list(props), "additionalProperties": False}


def label_schema(ids: Sequence[str], pb: Playbook, shape: Shape, *, keys: bool = True) -> dict[str, object]:
    """The strict schema of one LABEL call over `ids`. Strict mode wants every property required and no extra ones; the
    object shape shares one definition of a unit (`$defs`), so the schema grows by a property per unit, not by a whole unit."""
    unit = _closed(_unit_properties(pb, keys=keys))
    if shape == "object":
        out = _closed({i: {"$ref": "#/$defs/unit"} for i in ids})
        out["$defs"] = {"unit": unit}
        return out
    entry = _closed({"id": {"type": "string", "enum": list(ids)}, **_unit_properties(pb, keys=keys)})
    return _closed({"units": {"type": "array", "items": entry}})


def label_task_json(ids: Sequence[str], pb: Playbook, shape: Shape, *, keys: bool = True,
                    known: Mapping[str, str] | None = None) -> str:
    """The LABEL task for JSON output: the line task's rules, with the answer format described as JSON fields."""
    who = ('"units" is an array with one object for each unit, in this order, each with the unit\'s "id" and' if shape == "array"
           else "The answer has one property for each unit ID, in this order, and each holds")
    fields = '"label", "also", "flags"' + (', "key", "value", "mentions"' if keys else "")
    more = ('\nkey and value are the two parts of key=value, both empty when the unit has none. mentions is a list with one name '
            'to an item, empty when there are none.\n' if keys else "\n")
    rules = f"{key_rules(pb, known)}\n{mention_rules()}\n" if keys else ""
    return f"""TASK LABEL
Answer for each of these {len(ids)} units, in this order:
{", ".join(ids)}

Answer format: JSON that follows the schema you were given. {who} these fields: {fields}.
label is one of:
- a category code, when the unit states a point;
- {CONTINUES} when the unit only continues, qualifies, or repeats the point of a unit shortly before it;
- {NOTHING} when the unit states no point.
A unit that makes two separate points of two categories gets the main one in label and the other in also. This is rare; also is empty otherwise.
flags is a list of any of: {", ".join(pb.flags)}. Decide each flag for each unit on its own. Units labelled {CONTINUES} or {NOTHING} carry no flags.{more}{rules}Read each unit with the units around it before you label it."""


# --- reading an answer --------------------------------------------------------------------


def _structure(text: str) -> Iterator[tuple[int, str]]:
    """The brackets of a JSON text outside its strings, with their positions."""
    in_string = escaped = False
    for i, ch in enumerate(text):
        if in_string:
            in_string = escaped or ch != '"'
            escaped = ch == "\\" and not escaped
        elif ch == '"':
            in_string = True
        elif ch in "{}[]":
            yield i, ch


def _closers(text: str, depth: int) -> str | None:
    """`text` cut after its last complete unit and closed with the brackets still open, or None when no unit is complete.
    A unit is complete when the bracket that ends it brings the nesting back to `depth` (2: array shape, 1: object shape)."""
    stack: list[str] = []
    cut: tuple[int, str] | None = None
    for i, ch in _structure(text):
        if ch in "{[":
            stack.append("}" if ch == "{" else "]")
            continue
        if stack:
            stack.pop()
        if len(stack) == depth:
            cut = (i + 1, "".join(reversed(stack)))
    return None if cut is None else text[: cut[0]] + cut[1]


def _load(text: str, shape: Shape) -> object:
    """The answer's JSON; for a cut or invalid one, what it holds up to its last complete unit; None when nothing is left."""
    try:
        return json.loads(text)
    except ValueError:
        closed = _closers(text, 2 if shape == "array" else 1)
    try:
        return None if closed is None else json.loads(closed)
    except ValueError:
        return None


def read_entries(text: str, shape: Shape) -> list[tuple[str, Entry]]:
    """Every (unit ID, fields) the answer holds, in the order written: repeated and unknown IDs included, nothing else."""
    data = _load(text, shape)
    if not isinstance(data, dict):
        return []
    if shape == "object":
        return [(str(k), v) for k, v in data.items() if isinstance(v, dict)]
    units = data.get("units")
    rows = [u for u in units if isinstance(u, dict)] if isinstance(units, list) else []
    return [(str(u.get("id")), u) for u in rows]


def _strings(value: object) -> list[str]:
    return [x for x in value if isinstance(x, str)] if isinstance(value, list) else []


def _label_of_entry(entry: Entry, pb: Playbook) -> Label | None:
    label, also = entry.get("label"), entry.get("also")
    codes = [c for c in (label, also) if isinstance(c, str) and c]
    return label_of(codes, _strings(entry.get("flags")), pb)


def parse_labels_json(text: str, ids: Sequence[str], pb: Playbook, *, shape: Shape) -> dict[str, Label]:
    """Each unit's codes and flags, the same values `parse_labels` gives for the equivalent lines; a repeated ID keeps the last."""
    want = set(ids)
    out: dict[str, Label] = {}
    for uid, entry in read_entries(text, shape):
        label = _label_of_entry(entry, pb) if uid in want else None
        if label is not None:
            out[uid] = label
    return out


def parse_keys_json(text: str, ids: Sequence[str], *, shape: Shape) -> dict[str, KeyValue]:
    """(key, value) of each unit that has both, as `parse_keys` gives them."""
    want = set(ids)
    out: dict[str, KeyValue] = {}
    for uid, entry in read_entries(text, shape):
        key, value = clean_key(str(entry.get("key") or "")), " ".join(str(entry.get("value") or "").split())
        if uid in want and key and value:
            out[uid] = (key, value)
    return out


def parse_mentions_json(text: str, ids: Sequence[str], *, shape: Shape) -> dict[str, Names]:
    """The names of each unit that has any, as `parse_mentions` gives them."""
    want = set(ids)
    out: dict[str, Names] = {}
    for uid, entry in read_entries(text, shape):
        names = _names_of(";".join(_strings(entry.get("mentions")))) if uid in want else ()
        if names:
            out[uid] = names
    return out


def covered_json(text: str, ids: Sequence[str], pb: Playbook, *, shape: Shape) -> int:
    """How many of the units a JSON LABEL answer has a usable entry for."""
    return len(parse_labels_json(text, ids, pb, shape=shape))
