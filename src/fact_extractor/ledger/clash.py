"""Which answers to a conflict cannot be given together (DECISIONS 7.38). Pure: no model, no file.

An answer is an option of the conflict. Several may be picked at once; two of the picks clash when:

- `ask`: one is "Ask the buyer" (it stands alone: it changes nothing and leaves the conflict open);
- `source`: the conflict is a contradiction inside one document, where only one citation can win;
- `keep`: one changes nothing ("Keep...") and the other changes something;
- `same`: both make a change to the same fact or the same key, with different results.

The first rule that applies names the pair. A pair is `Clash(a, b, why)` with `a < b`, the options' indexes.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from ..domain.records import Rec, flag, rec_list, text
from ..domain.types import Json

ASK = "ask"
SOURCE = "source"
KEEP = "keep"
SAME = "same"


@dataclass(frozen=True)
class Clash:
    a: int
    b: int
    why: str


def exclusive(conflict: Mapping[str, Json]) -> list[int]:
    """The options that stand alone: "Ask the buyer" (they carry `question`)."""
    return [i for i, o in enumerate(rec_list(conflict.get("options"))) if flag(o, "question")]


def _claim(change: Rec) -> tuple[tuple[str, str], str]:
    """What one change says about the thing it touches: ((kind, id), result). The thing is a fact or a value's key; the
    result is the fact gone, flagged, edited, or the value set or retired."""
    op = text(change, "op")
    if op in ("set_value", "retire"):
        return ("key", text(change, "key")), f"{op}:{text(change, 'value')}"
    if op == "delete":
        return ("fact", text(change, "fact_id")), "gone"
    if change.get("add_flag"):
        return ("fact", text(change, "fact_id")), f"flag:{text(change, 'add_flag')}"
    return ("fact", text(change, "fact_id")), "edit:" + json.dumps(change.get("fields"), sort_keys=True)


def _claims(option: Rec) -> dict[tuple[str, str], set[str]]:
    out: dict[tuple[str, str], set[str]] = {}
    for ch in rec_list(option.get("changes")):
        target, result = _claim(ch)
        out.setdefault(target, set()).add(result)
    return out


def _why(conflict: Mapping[str, Json], first: Rec, second: Rec) -> str:
    """Why two options clash, or "" when they do not."""
    if flag(first, "question") or flag(second, "question"):
        return ASK
    if conflict.get("kind") == "source":
        return SOURCE
    one, other = _claims(first), _claims(second)
    if bool(one) != bool(other):
        return KEEP
    if any(one[t] != other[t] for t in one.keys() & other.keys()):
        return SAME
    return ""


def clashes(conflict: Mapping[str, Json], picks: Iterable[int]) -> list[Clash]:
    """The pairs among the picked options that clash, in order of the options. An index outside the options is ignored (the
    caller validates it)."""
    opts = rec_list(conflict.get("options"))
    chosen = sorted({i for i in picks if 0 <= i < len(opts)})
    out: list[Clash] = []
    for n, a in enumerate(chosen):
        for b in chosen[n + 1:]:
            why = _why(conflict, opts[a], opts[b])
            if why:
                out.append(Clash(a, b, why))
    return out


def all_clashes(conflict: Mapping[str, Json]) -> list[Clash]:
    """The clashing pairs among all the options: what the card shows before anything is picked."""
    return clashes(conflict, range(len(rec_list(conflict.get("options")))))
