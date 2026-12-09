"""What a tool tells the model when its arguments do not fit: each error names the argument, says what is wrong, and says what to
send instead (the arguments there are, or the argument's own description and its allowed values)."""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, ValidationError
from pydantic_core import ErrorDetails

from ..domain.types import Json
from .schema import schema_of


def _step(node: Json, part: str | int) -> Json:
    """The schema node under one step of an error's location: a property of an object, or the items of an array."""
    if not isinstance(node, dict):
        return None
    if isinstance(part, int):
        return node.get("items")
    props = node.get("properties")
    return props.get(part) if isinstance(props, dict) else None


def _node_at(root: Json, loc: Sequence[str | int]) -> Json:
    node = root
    for part in loc:
        node = _step(node, part)
        if node is None:
            return None
    return node


def _allowed(node: Json) -> list[str]:
    """The values an argument may take, when it is a choice (or a list of choices)."""
    if not isinstance(node, dict):
        return []
    choices = node.get("enum")
    return [str(v) for v in choices if v != ""] if isinstance(choices, list) else _allowed(node.get("items"))


def _where(loc: Sequence[str | int]) -> str:
    return ".".join(str(p) for p in loc)


def _error(root: Json, err: ErrorDetails) -> str:
    loc = err["loc"]
    if err["type"] == "extra_forbidden":
        parent = _node_at(root, loc[:-1])
        props = parent.get("properties") if isinstance(parent, dict) else None
        names = ", ".join(map(str, props)) if isinstance(props, dict) else ""
        at = _where(loc[:-1])
        send = f"the arguments are: {names}" if names else "it takes no arguments: send {}"
        return f"{at + ': ' if at else ''}unknown argument {loc[-1]}; {send}"
    node = _node_at(root, loc)
    parts = [f"{_where(loc)}: {'required' if err['type'] == 'missing' else err['msg']}"]
    described = node.get("description") if isinstance(node, dict) else None
    if isinstance(described, str):
        parts.append(described)
    allowed = _allowed(node)
    if allowed:
        parts.append("one of: " + ", ".join(allowed))
    return "; ".join(parts)


def bad_arguments(model: type[BaseModel], e: ValidationError) -> str:
    """The refusal for arguments that do not fit `model`, one entry for each error."""
    root: Json = schema_of(model)
    return "bad arguments: " + " | ".join(_error(root, x) for x in e.errors())
