"""Precision and recall of the extractor's unit labels against a label file (docs/unit-labels.md).

Input: a label file (label_file.py) and the per-unit voted labels of a run (`labels.json` of a stored result: one row per unit
with `id`, `label` and `also`).

The yardstick of a sampled unit is its `human` cell. A unit with none is "unreviewed" and is left out of the figures. The same
figures are also given over the units where `reference` and `second` agree, marked PROVISIONAL: nobody has checked those.

Rules, all of them:

- A unit is a point when it is coded or continues a coded unit. "Is this unit a point at all": precision is the share of units the
  extractor calls a point that the yardstick calls a point; recall the share of yardstick points the extractor calls a point.
- Continuation rule: a unit the extractor labels `=` is part of the fact of the coded unit before it and takes that unit's code(s)
  (a chain of `=` units takes the code of the unit that opens it). A `=` after a unit that is not coded (`-` or unanswered), or at the
  start of the document, states no point. A yardstick `=` (a person or the annotator says the unit continues the point before it)
  counts as a point for the first measure, but names no category: such units are left out of every per-category figure and the
  confusion table, since the unit before it is usually not in the sample.
- Per category: the extractor's codes of a unit are its label and its second code (`also`). Precision of C: units whose extractor
  codes hold C and whose yardstick accepts C, over units whose extractor codes hold C. Recall of C: the same numerator over units
  whose yardstick accepts C. A yardstick `C/R` accepts either.
- Confusion: for each unit with a yardstick that is not `=`, the pair (yardstick, extractor). A unit the extractor got right is
  counted under the code they share; a wrong one under the yardstick's main code and the extractor's label (`-` for no point).
- Reference without a second opinion: `reference` empty counts as "no point" only for the PROVISIONAL figures, and only where
  `second` says `-` too. The reference lists only hold positives, so those figures flatter the extractor: units where the reference
  and the annotator differ are exactly the ones left out.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from ..domain.records import Rec, text
from ..domain.types import Json
from .label_file import CONTINUES, NONE, Row, tokens


@dataclass(frozen=True)
class Prediction:
    """What the extractor says of one unit, after the continuation rule: its codes (empty for no point)."""

    codes: tuple[str, ...]
    continued: bool = False  # the unit is a `=` that took the codes of the unit before


def predictions(rows: Sequence[Rec], codes: Sequence[str]) -> dict[str, Prediction]:
    """The prediction for every unit of a result's `labels.json` rows, in document order, with the continuation rule applied."""
    out: dict[str, Prediction] = {}
    current: tuple[str, ...] = ()
    for r in rows:
        label, also = text(r, "label"), text(r, "also")
        if label in codes:
            current = (label, also) if also else (label,)
            out[text(r, "id")] = Prediction(current)
        elif label == CONTINUES and current:
            out[text(r, "id")] = Prediction(current, continued=True)
        else:
            current = ()
            out[text(r, "id")] = Prediction(())
    return out


@dataclass(frozen=True)
class Yard:
    """The yardstick of one unit: its accepted labels in the cell's order."""

    cell: tuple[str, ...]

    @property
    def point(self) -> bool:
        return self.cell != (NONE,)

    @property
    def continues(self) -> bool:
        """It says the unit continues the point before it: no category is named."""
        return self.cell == (CONTINUES,)

    @property
    def codes(self) -> tuple[str, ...]:
        return tuple(c for c in self.cell if c not in (NONE, CONTINUES))


def agreed(row: Row) -> Yard | None:
    """The provisional yardstick: what `reference` and `second` both say, or None when they differ, when the annotator was unsure
    or gave no label. An empty reference reads as `-`."""
    second = tokens(row.second)
    if not second or row.unsure:
        return None
    ref = tokens(row.reference) or (NONE,)
    both = tuple(t for t in ref if t in second)
    return Yard(both) if both else None


def reviewed(row: Row) -> Yard | None:
    cell = tokens(row.human)
    return Yard(cell) if cell else None


@dataclass
class Figures:
    """Counts over the units of one yardstick."""

    units: int = 0
    point: Counter[str] = field(default_factory=Counter)  # tp, fp, fn, tn of "is this unit a point"
    predicted: Counter[str] = field(default_factory=Counter)  # per code: units the extractor gave it
    wanted: Counter[str] = field(default_factory=Counter)  # per code: units whose yardstick accepts it
    right: Counter[str] = field(default_factory=Counter)  # per code: both
    confusion: Counter[tuple[str, str]] = field(default_factory=Counter)  # (yardstick main, extractor main)


def _point_cell(y: Yard, p: Prediction) -> str:
    got = bool(p.codes)
    return ("tp" if got else "fn") if y.point else ("fp" if got else "tn")


def _category(f: Figures, y: Yard, p: Prediction) -> None:
    if y.continues:
        return
    shared = [c for c in y.codes if c in p.codes]
    f.predicted.update(set(p.codes))
    f.wanted.update(set(y.codes))
    f.right.update(shared)
    f.confusion[(shared[0] if shared else y.cell[0], shared[0] if shared else (p.codes[0] if p.codes else NONE))] += 1


def add(f: Figures, y: Yard, p: Prediction) -> None:
    f.units += 1
    f.point[_point_cell(y, p)] += 1
    _category(f, y, p)


def ratio(n: int, d: int) -> float | None:
    return round(n / d, 3) if d else None


def point_precision(f: Figures) -> float | None:
    return ratio(f.point["tp"], f.point["tp"] + f.point["fp"])


def point_recall(f: Figures) -> float | None:
    return ratio(f.point["tp"], f.point["tp"] + f.point["fn"])


@dataclass
class Scored:
    reviewed: Figures
    provisional: Figures
    n_rows: int
    n_reviewed: int
    n_provisional: int
    missing: list[str]  # sampled units the run has no label for


def score(rows: Sequence[Row], preds: Mapping[str, Prediction]) -> Scored:
    """The figures over the reviewed units, and the provisional ones over the units where reference and second agree."""
    human, prov = Figures(), Figures()
    missing = [r.unit_id for r in rows if r.unit_id not in preds]
    for r in rows:
        p = preds.get(r.unit_id)
        if p is None:
            continue
        if (y := reviewed(r)) is not None:
            add(human, y, p)
        if (a := agreed(r)) is not None:
            add(prov, a, p)
    return Scored(human, prov, len(rows), human.units, prov.units, missing)


# --- the report -----------------------------------------------------------------------------


def _fmt(v: float | None) -> str:
    return "n/a" if v is None else f"{v:.3f}"


def _point_lines(f: Figures) -> list[str]:
    p = f.point
    return [f"  is the unit a point at all: precision {_fmt(point_precision(f))}, recall {_fmt(point_recall(f))}  "
            f"(true {p['tp']}, false positive {p['fp']}, missed {p['fn']}, true none {p['tn']})"]


def _category_lines(f: Figures) -> list[str]:
    lines = [f"  {'code':5}{'precision':>10}{'recall':>8}{'extractor':>11}{'yardstick':>11}"]
    for c in sorted(set(f.predicted) | set(f.wanted)):
        lines.append(f"  {c:5}{_fmt(ratio(f.right[c], f.predicted[c])):>10}{_fmt(ratio(f.right[c], f.wanted[c])):>8}"
                     f"{f.predicted[c]:>11}{f.wanted[c]:>11}")
    return lines


def _confusion_lines(f: Figures, top: int) -> list[str]:
    wrong = [(k, n) for k, n in f.confusion.most_common() if k[0] != k[1]]
    if not wrong:
        return ["  no unit with a wrong code"]
    return [f"  yardstick {a} -> extractor {b}: {n}" for (a, b), n in wrong[:top]]


def section(title: str, f: Figures, top: int = 12) -> list[str]:
    if not f.units:
        return [title, "  no units"]
    return [title, *_point_lines(f), *_category_lines(f), "  confusion (wrong codes, largest first)", *_confusion_lines(f, top)]


def report(s: Scored) -> str:
    lines = [f"units in the label file {s.n_rows}: reviewed by a person {s.n_reviewed}, unreviewed {s.n_rows - s.n_reviewed}"]
    if s.missing:
        lines.append(f"{len(s.missing)} sampled units have no label in the run (left out), for example {', '.join(s.missing[:3])}")
    lines += ["", *section("REVIEWED UNITS (the yardstick is the human column)", s.reviewed)]
    lines += ["", *section(f"PROVISIONAL, NOT CHECKED BY A PERSON: {s.n_provisional} units where the reference and the second "
                           "annotator agree (they flatter the extractor: the disagreements are left out)", s.provisional)]
    return "\n".join(lines)


def as_json(s: Scored) -> Rec:
    def one(f: Figures) -> Rec:
        cats: dict[str, Json] = {c: {"precision": ratio(f.right[c], f.predicted[c]), "recall": ratio(f.right[c], f.wanted[c])}
                                 for c in sorted(set(f.predicted) | set(f.wanted))}
        confusion: list[Json] = [{"yardstick": a, "extractor": b, "units": n} for (a, b), n in f.confusion.most_common() if a != b]
        counts: dict[str, Json] = {k: n for k, n in f.point.items()}
        return {"units": f.units, "point_precision": point_precision(f), "point_recall": point_recall(f),
                "counts": counts, "by_category": cats, "confusion": confusion}
    return {"rows": s.n_rows, "reviewed": s.n_reviewed, "provisional_units": s.n_provisional,
            "reviewed_figures": one(s.reviewed), "provisional_figures": one(s.provisional)}
