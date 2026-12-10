"""The JSON a model's answer holds, from its first `{` to its last `}` (a ```json fence or words around it are allowed)."""

from __future__ import annotations

import json

from .records import Rec
from .types import Json


def braced_json(raw: str) -> Json:
    """The JSON value between the first `{` and the last `}` of `raw`; None when there is no such span. Raises
    json.JSONDecodeError (a ValueError) when the span is not JSON."""
    start, end = raw.find("{"), raw.rfind("}")
    return json.loads(raw[start : end + 1]) if start != -1 and end > start else None


def json_object(raw: str) -> Rec:
    """The JSON object of an answer (a ```json fence is allowed); ValueError when there is none."""
    try:
        data = braced_json(raw)
    except json.JSONDecodeError as e:
        raise ValueError("the model's answer is not JSON") from e
    if not isinstance(data, dict):
        raise ValueError("the model's answer is not a JSON object")
    return data
