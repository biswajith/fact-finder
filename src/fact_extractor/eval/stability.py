"""How far two runs on the same document agree (docs/DECISIONS.md 0.6 and Measurements M1, M2).

The model never words a fact the same way twice, so runs are compared on what they
cite and how they file it, not on text:

- `id_agreement`: shared cited IDs over all cited IDs. Did both runs find the same
  source sentences?
- `code_agreement`: of the IDs both runs cite, the share filed under the same set of
  codes. Did both runs put those sentences in the same categories?
- `fact_id_agreement`: shared fact IDs over all fact IDs. What a consumer that keys
  on `fact_id` sees as unchanged.

All three are 1.0 for two identical runs. No model call.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Sequence

from ..domain.records import Rec, items, recs, text
from ..domain.types import Json


def _codes_by_id(records: Sequence[Rec]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = defaultdict(set)
    for r in records:
        for c in recs(r, "citations"):
            out[text(c, "id")].add(text(r, "category"))
    return out


def _share(both: int, total: int) -> float | None:
    return round(both / total, 3) if total else None


def _flips(ca: dict[str, set[str]], cb: dict[str, set[str]], both: set[str]) -> list[Json]:
    """(codes only one run used for an ID, codes only the other used), most common first."""
    flips: Counter[tuple[str, str]] = Counter()
    for i in both:
        if ca[i] != cb[i]:
            x, y = sorted(("".join(sorted(ca[i] - cb[i])), "".join(sorted(cb[i] - ca[i]))))
            flips[(x, y)] += 1
    return [[[x, y], n] for (x, y), n in flips.most_common()]


def _by_category(a: Sequence[Rec], b: Sequence[Rec], ca: dict[str, set[str]], *, cb: dict[str, set[str]], both: set[str]) -> Rec:
    cats = sorted({text(r, "category") for r in [*a, *b]})
    return {c: {"a": sum(1 for r in a if text(r, "category") == c), "b": sum(1 for r in b if text(r, "category") == c),
                "ids_both": sum(1 for i in both if c in ca[i] and c in cb[i])} for c in cats}


def compare_runs(a: Sequence[Rec], b: Sequence[Rec]) -> Rec:
    ca, cb = _codes_by_id(a), _codes_by_id(b)
    both = set(ca) & set(cb)
    same = [i for i in both if ca[i] == cb[i]]
    fa, fb = {text(r, "fact_id") for r in a}, {text(r, "fact_id") for r in b}
    return {
        "facts": [len(a), len(b)],
        "cited_ids": [len(ca), len(cb)],
        "cited_both": len(both),
        "id_agreement": _share(len(both), len(set(ca) | set(cb))),
        "same_codes": len(same),
        "code_agreement": _share(len(same), len(both)),
        "same_fact_id": len(fa & fb),
        "fact_id_agreement": _share(len(fa & fb), len(fa | fb)),
        "by_category": _by_category(a, b, ca, cb=cb, both=both),
        "code_flips": _flips(ca, cb, both),
    }


def _first_cite(r: Rec, default: str) -> str:
    cites = recs(r, "citations")
    return text(cites[0], "id") if cites else default


def diff(old: Sequence[Rec], new: Sequence[Rec]) -> Rec:
    """What a new extraction changed, by fact ID (the ID is the source unit)."""
    a = {text(r, "fact_id"): r for r in old}
    b = {text(r, "fact_id"): r for r in new}
    both = set(a) & set(b)
    recoded = sorted(f"{_first_cite(b[i], i)}: {text(a[i], 'category')} -> {text(b[i], 'category')}"
                     for i in both if text(a[i], "category") != text(b[i], "category"))
    kept = [i for i in both if text(a[i], "category") == text(b[i], "category")]
    return {
        "same": len(kept),
        "recoded": [*recoded],
        "added": len(set(b) - set(a)),
        "removed": len(set(a) - set(b)),
        "flags_changed": sum(sorted(map(str, items(a[i], "flags"))) != sorted(map(str, items(b[i], "flags"))) for i in kept),
    }
