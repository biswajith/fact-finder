"""Which answers to a conflict cannot be given together (DECISIONS 7.38). Pure: no model, no file.

An answer is an option of the conflict. Several may be picked at once; two of the picks clash when:

- `ask`: one is "Ask the buyer" (it stands alone: it changes nothing and leaves the conflict open);
- `source`: the conflict is a contradiction inside one document, where only one citation can win;
- `keep`: one changes nothing ("Keep...") and the other changes something;
- `decide`: a company-rule conflict (origin `policy`): any two picks (approved and declined cannot both hold);
- `same`: both make a change to the same fact or the same key, with different results.

The first rule that applies names the pair. A pair is `Clash(a, b, why)` with `a < b`, the options' indexes.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from ..domain import words
from ..domain.records import Rec, flag, rec_list, text
from ..domain.types import Json
from .errors import BadRequest, Conflict

ASK = "ask"
SOURCE = "source"
KEEP = "keep"
SAME = "same"
DECIDE = "decide"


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
    if conflict.get("origin") == "policy":
        return DECIDE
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


def clash_sentence(conflict: Mapping[str, Json], found: Iterable[Clash]) -> str:
    """The clashing pairs in words: "Use the first and Keep both (why); ..." (the labels of the options, then the reason)."""
    opts = rec_list(conflict.get("options"))
    return "; ".join(f"{text(opts[x.a], 'label')} and {text(opts[x.b], 'label')} ({words.clash_reason(x.why)})" for x in found)


class Clashing(Conflict):
    """Picks that cannot be given together: a 409 whose body lists the pairs (the API's `ClashRefusal`); nothing is written."""

    def __init__(self, conflict: Mapping[str, Json], found: list[Clash]) -> None:
        super().__init__("these answers cannot be given together: " + clash_sentence(conflict, found))
        self.clashes = found


def checked_picks(conflict: Mapping[str, Json], options: list[int]) -> list[Clash]:
    """The pairs among the picked options that clash, once the picks are checked. BadRequest, with what was wrong, for an option outside
    the conflict's, one given twice, or an exclusive one ("Ask the buyer") sent with others."""
    opts = rec_list(conflict.get("options"))
    if any(not 0 <= i < len(opts) for i in options):
        raise BadRequest(f"option must be between 0 and {len(opts) - 1}")
    if len(set(options)) != len(options):
        raise BadRequest("an option was given twice")
    alone = [i for i in exclusive(conflict) if i in options]
    if alone and len(options) > 1:
        raise BadRequest(f'"{text(opts[alone[0]], "label")}" stands alone: send it without the other options')
    return clashes(conflict, options)
