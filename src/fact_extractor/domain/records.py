"""Reading the JSON records the pipeline stores (facts, units, relation rows) with their types checked.

A fact record is a `dict[str, Json]`: its fields are the stored file's fields, never renamed. These helpers narrow a
field to what the caller expects and give the empty value when it is missing or of another type.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from .types import Json

Rec = dict[str, Json]


def text(rec: Mapping[str, Json], key: str, default: str = "") -> str:
    value = rec.get(key)
    return value if isinstance(value, str) else default


def number(rec: Mapping[str, Json], key: str, default: int = 0) -> int:
    value = rec.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else default


def flag(rec: Mapping[str, Json], key: str) -> bool:
    return rec.get(key) is True


def items(rec: Mapping[str, Json], key: str) -> list[Json]:
    value = rec.get(key)
    return list(value) if isinstance(value, list) else []


def recs(rec: Mapping[str, Json], key: str) -> list[Rec]:
    """The list of objects at `key` (anything else in it is skipped)."""
    return [v for v in items(rec, key) if isinstance(v, dict)]


def page_labels(rec: Mapping[str, Json]) -> str:
    """The page labels a fact cites, in order, each once, joined with "; "."""
    return "; ".join(dict.fromkeys(text(c, "page_label") for c in recs(rec, "citations") if text(c, "page_label")))


def strs(rec: Mapping[str, Json], key: str) -> list[str]:
    return [v for v in items(rec, key) if isinstance(v, str)]


def sub(rec: Mapping[str, Json], key: str) -> Rec:
    value = rec.get(key)
    return value if isinstance(value, dict) else {}


def rec_of(value: Json) -> Rec:
    """`value` when it is an object, else an empty one."""
    return value if isinstance(value, dict) else {}


def rec_list(value: Json) -> list[Rec]:
    """The objects in `value` when it is a list."""
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def as_list(values: Iterable[Json]) -> list[Json]:
    """A `list[Json]` of any iterable of JSON values (a list of objects is not a list of JSON to the type checker)."""
    return list(values)


def is_q(rec: Mapping[str, Json]) -> bool:
    """Whether the fact is a contradiction (category Q)."""
    return text(rec, "category") == "Q"


def is_replaced(rec: Mapping[str, Json]) -> bool:
    """Whether the fact carries the flag `replaced`."""
    return "replaced" in items(rec, "flags")


def is_example(rec: Mapping[str, Json]) -> bool:
    """Whether the fact carries the flag `example`: a worked example or sample answer, never a requirement (DECISIONS 3.16)."""
    return "example" in items(rec, "flags")


def add_flag(rec: Rec, name: str) -> None:
    """Add the flag `name` to the fact's flags, once."""
    if name not in items(rec, "flags"):
        rec["flags"] = [*items(rec, "flags"), name]
