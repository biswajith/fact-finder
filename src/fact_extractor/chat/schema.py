"""Tool argument schemas, generated from the pydantic model of each tool's arguments (harness rule R23).

pydantic's own JSON schema carries titles, defaults, `$ref`s and `anyOf: [X, null]` for an optional field. The model is sent
a plainer form: nested models inlined, titles and defaults left out, an optional field as its own type, and an object always
with its `required` list. Where a field is a choice (a category, a flag), the model's field is a plain `str` and the choice is
written into the schema (`enum`); the domain code that owns the choice refuses a wrong one, with its own message.
"""

from __future__ import annotations

from collections.abc import Mapping

from pydantic import BaseModel

from ..domain.records import Rec
from ..domain.types import Json

_KEPT = ("type", "enum", "description")


def _optional(node: Mapping[str, Json]) -> Json:
    """`{anyOf: [X, null], ...}` as X with the other keys of the node; the node itself when it is any other `anyOf`."""
    options = node.get("anyOf")
    if not isinstance(options, list):
        return None
    real = [o for o in options if not (isinstance(o, dict) and o.get("type") == "null")]
    return real[0] if len(real) == 1 and len(real) < len(options) else None


def _object(node: Mapping[str, Json], defs: Mapping[str, Json]) -> Rec:
    props = node.get("properties")
    properties = {str(k): _node(v, defs) for k, v in props.items()} if isinstance(props, dict) else {}
    required = node.get("required")
    out: Rec = {"type": "object", "properties": properties, "required": [r for r in required if isinstance(r, str)]
                if isinstance(required, list) else []}
    if isinstance(node.get("description"), str):
        out["description"] = node["description"]
    return out


def _node(raw: Json, defs: Mapping[str, Json]) -> Json:
    """One schema node, cleaned (see the module docstring)."""
    if not isinstance(raw, dict):
        return raw
    ref = raw.get("$ref")
    if isinstance(ref, str):
        return _node({**{k: v for k, v in raw.items() if k != "$ref"}, **_as_rec(defs.get(ref.rsplit("/", 1)[-1]))}, defs)
    inner = _optional(raw)
    if inner is not None:
        merged = {**{k: v for k, v in raw.items() if k != "anyOf"}, **_as_rec(_node(inner, defs))}
        return _node(merged, defs)
    if raw.get("type") == "object" or "properties" in raw:
        return _object(raw, defs)
    out: Rec = {k: raw[k] for k in _KEPT if k in raw}
    if raw.get("type") == "array":
        out["items"] = _node(raw.get("items"), defs)
    return out


def _as_rec(value: Json) -> Rec:
    return value if isinstance(value, dict) else {}


def schema_of(model: type[BaseModel]) -> Rec:
    """The parameters schema of a tool whose arguments are `model`."""
    raw: Json = model.model_json_schema()
    defs = _as_rec(_as_rec(raw).get("$defs"))
    return _as_rec(_node(raw, defs))
