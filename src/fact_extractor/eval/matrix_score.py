"""Score a bid's compliance matrix against a reference set (`evals/matrix/<rfp>.json`, format in its README). No model.

Everything is matched by the units things come from, not by wording: a reference requirement is found when a row
shares a unit with it. The report lists every miss and every extra row; with 50 to 250 rows per RFP the lists are what
to read, not the percentages.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from ..bid.manifest import Bid
from ..domain.records import Rec, recs, sub, text
from ..ledger import Ledger
from ..llm import Scripted
from ..matrix import NONE, VOLUME, WHOLE, MatrixService, Part, Row, View
from ..matrix.model import compact
from ..store import Layout

_NUMBER = re.compile(r"\d[\d,]*")


def unit_refs(cites: Sequence[Rec], docs: Mapping[str, int]) -> set[str]:
    """`rfp:p7.5` to `d2:p7.5`, with the reference's document keys."""
    out = set()
    for c in cites:
        key, _, uid = text(c, "at").partition(":")
        if key in docs:
            out.add(f"d{docs[key]}:{uid}")
    return out


@dataclass
class Score:
    requirements: int = 0
    found: list[str] = field(default_factory=list)  # reference IDs with a row in the matrix
    not_in_matrix: list[str] = field(default_factory=list)  # found, but placed outside the proposal, unplaced or excluded
    missed: list[Rec] = field(default_factory=list)  # no row at all
    outside_in_matrix: list[str] = field(default_factory=list)  # a rule outside the proposal that became a matrix row
    extra: list[Row] = field(default_factory=list)  # matrix rows that match nothing in the reference
    rows_per_requirement: dict[str, int] = field(default_factory=dict)
    place_right: list[str] = field(default_factory=list)
    place_wrong: list[tuple[str, list[str], list[str]]] = field(default_factory=list)  # id, reference, app
    place_extra: dict[str, list[str]] = field(default_factory=dict)  # id -> places the app adds beyond the reference
    blocks_found: int = 0
    blocks: int = 0
    blocks_missed: list[str] = field(default_factory=list)
    kind_wrong: list[tuple[str, str, str]] = field(default_factory=list)  # label, reference, app
    parts_found: list[str] = field(default_factory=list)
    parts_missed: list[str] = field(default_factory=list)
    limit_wrong: list[tuple[str, str, str]] = field(default_factory=list)


def part_map(outline: Sequence[Rec], parts: Sequence[Part], docs: Mapping[str, int]) -> dict[str, str]:
    """Reference outline ID to the app's part key: by the unit that names it, else by its title."""
    by_cite = {f"d{p.doc_no}:{p.cite}": p.key for p in parts}
    out: dict[str, str] = {}
    for o in outline:
        cite = next(iter(unit_refs([sub(o, "cite")], docs)), "")
        key = by_cite.get(cite) or _by_title(text(o, "title"), parts)
        if key:
            out[text(o, "id")] = key
    return out


def _by_title(title: str, parts: Sequence[Part]) -> str:
    """The part whose title is in the reference's title, or holds it ("Requirements Compliance Matrix" in "Attachment
    A, Requirements Compliance Matrix (Excel)"); the longest wins."""
    want = compact(title)
    found = [p for p in parts if compact(p.title) and (compact(p.title) in want or want in compact(p.title))]
    return max(found, key=lambda p: len(p.title)).key if found else ""


def _target(t: str, mapping: Mapping[str, str]) -> str:
    if t in mapping:
        return mapping[t]
    if t == "whole":
        return WHOLE
    if t.startswith("whole:"):
        return VOLUME + t.removeprefix("whole:")
    return t


def resolve(t: str, mapping: Mapping[str, str], parts: Sequence[Part]) -> str:
    """A reference target as the app writes it: an outline ID to its part key, `whole:V1` to the app's volume."""
    got = _target(t, mapping)
    volumes = {VOLUME + p.volume for p in parts if p.volume}
    return next((v for v in sorted(volumes) if _same_volume(got, v)), got)


def _is(want: str, got: str) -> bool:
    return want == got or _same_volume(want, got)


def _same_volume(ref_t: str, app_t: str) -> bool:
    """`whole:V1` against `volume:Volume 1`: the reference writes volumes as V1, the buyer as "Volume 1"."""
    if not (ref_t.startswith(VOLUME) and app_t.startswith(VOLUME)):
        return False
    a, b = _NUMBER.findall(ref_t), _NUMBER.findall(app_t)
    return bool(a) and a == b


def score(view: View, ref: Rec, docs: Mapping[str, int]) -> Score:
    """`docs`: the reference's document keys (`rfp`, `workbook`) to the bid's document numbers."""
    s = Score()
    _score_rows(s, view, ref, docs=docs)
    _score_blocks(s, view, ref, docs=docs)
    _score_outline(s, view, ref, docs=docs)
    return s


def _score_rows(s: Score, view: View, ref: Rec, *, docs: Mapping[str, int]) -> None:
    mapping = part_map(recs(ref, "outline"), view.parts, docs)
    elsewhere = [*view.outside, *view.unplaced, *view.excluded]
    reqs = recs(ref, "requirements")
    s.requirements = len(reqs)
    matched: set[str] = set()
    for r in reqs:
        units = unit_refs(recs(r, "cites"), docs)
        mine = [row for row in view.rows if units & set(row.units)]
        matched |= {row.key for row in mine}
        rid = text(r, "id")
        if mine:
            s.found.append(rid)
            s.rows_per_requirement[rid] = len(mine)
            _score_place(s, r, mine, mapping=mapping)
        elif any(units & set(row.units) for row in elsewhere):
            s.not_in_matrix.append(rid)
        else:
            s.missed.append(r)
    for r in recs(ref, "outside"):
        units = unit_refs(recs(r, "cites"), docs)
        hit = [row for row in view.rows if units & set(row.units)]
        if hit:
            s.outside_in_matrix.append(text(r, "id"))
            matched |= {row.key for row in hit}
    s.extra = [row for row in view.rows if row.key not in matched]


def _score_place(s: Score, r: Rec, mine: Sequence[Row], *, mapping: Mapping[str, str]) -> None:
    """Right when every place the reference gives is there; the places beyond those are counted apart, so a row put
    everywhere does not score as right and nothing else."""
    rid = text(r, "id")
    want = [_target(text(t, "to"), mapping) for t in recs(r, "targets")]
    got = list(dict.fromkeys(t for row in mine for t in row.place.targets))
    if all(any(_is(w, g) for g in got) for w in want) and NONE not in got:
        s.place_right.append(rid)
    else:
        s.place_wrong.append((rid, want, got))
    extra = [g for g in got if g != NONE and not any(_is(w, g) for w in want)]
    if extra:
        s.place_extra[rid] = extra


def _score_blocks(s: Score, view: View, ref: Rec, *, docs: Mapping[str, int]) -> None:
    starts = {f"d{b.block.doc_no}:{b.block.start}": b.block for b in view.blocks}
    for b in recs(ref, "blocks"):
        s.blocks += 1
        ok = [starts[u] for u in sorted(unit_refs(recs(b, "start"), docs)) if u in starts]
        if not ok:
            s.blocks_missed.append(text(b, "label"))
            continue
        s.blocks_found += 1
        if ok[0].kind != text(b, "kind"):
            s.kind_wrong.append((text(b, "label"), text(b, "kind"), ok[0].kind))


def _score_outline(s: Score, view: View, ref: Rec, *, docs: Mapping[str, int]) -> None:
    mapping = part_map(recs(ref, "outline"), view.parts, docs)
    parts = {p.key: p for p in view.parts}
    for o in recs(ref, "outline"):
        oid = text(o, "id")
        if oid not in mapping:
            s.parts_missed.append(f"{oid} {text(o, 'title')}")
            continue
        s.parts_found.append(oid)
        want = _NUMBER.findall(text(o, "limit").split(";")[0])
        got = _NUMBER.findall(parts[mapping[oid]].limit)
        if want and want[:1] != got[:1]:
            s.limit_wrong.append((oid, text(o, "limit"), parts[mapping[oid]].limit))


def report(s: Score, ref: Rec) -> str:
    """The score in words, with every miss listed."""
    by_id = {text(r, "id"): r for r in [*recs(ref, "requirements"), *recs(ref, "outside")]}
    lines = [
        f"Requirements: {len(s.found)} of {s.requirements} have a row in the matrix; {len(s.not_in_matrix)} have a row "
        f"outside it; {len(s.missed)} have none.",
        f"Rows: {len(s.extra)} matrix rows match no reference requirement; {len(s.outside_in_matrix)} are rules the "
        "reference keeps outside the proposal.",
        f"Grain: {sum(s.rows_per_requirement.values())} rows for {len(s.rows_per_requirement)} requirements found.",
        f"Places: {len(s.place_right)} right, {len(s.place_wrong)} not; {sum(map(len, s.place_extra.values()))} places "
        f"beyond the reference's, on {len(s.place_extra)} requirements.",
        f"Blocks: {s.blocks_found} of {s.blocks} starts found; {len(s.kind_wrong)} of those with another kind.",
        f"Outline: {len(s.parts_found)} of {len(s.parts_found) + len(s.parts_missed)} parts; {len(s.limit_wrong)} limits differ.",
    ]
    lines += ["", "Missed requirements:"] + [f"  {text(r, 'id')} [{text(r, 'block')}] {text(r, 'text')}" for r in s.missed]
    lines += ["", "Found outside the matrix:"] + [f"  {i} {text(by_id[i], 'text')}" for i in s.not_in_matrix]
    lines += ["", "Rules outside the proposal that are matrix rows:"] + [f"  {i} {text(by_id[i], 'text')}" for i in s.outside_in_matrix]
    lines += ["", "Matrix rows that match nothing:"] + [f"  {r.ref}: {r.text} ({', '.join(r.units[:2])})" for r in s.extra]
    lines += ["", "Places that differ (reference / app):"] + [f"  {i}: {w} / {g}" for i, w, g in s.place_wrong]
    lines += ["", "Places beyond the reference's:"] + [f"  {i}: {', '.join(g)}" for i, g in s.place_extra.items()]
    lines += ["", "Blocks missed:"] + [f"  {b}" for b in s.blocks_missed]
    lines += ["", "Kinds that differ (reference / app):"] + [f"  {b}: {w} / {g}" for b, w, g in s.kind_wrong]
    lines += ["", "Parts missed:"] + [f"  {p}" for p in s.parts_missed]
    lines += ["", "Limits that differ (reference / app):"] + [f"  {p}: {w} / {g}" for p, w, g in s.limit_wrong]
    return "\n".join(lines) + "\n"


def documents_of(ref: Rec, numbers: Mapping[str, int]) -> dict[str, int]:
    """The reference's document keys to the bid's numbers, by doc_id (`numbers`: doc_id to number).
    Raises ValueError when the bid lacks a document the reference names: it is the wrong bid, or a document is missing."""
    docs = sub(ref, "documents")
    missing = [text(docs, k) for k in docs if text(docs, k) not in numbers]
    if missing:
        raise ValueError(f"the reference names documents the bid does not have: {', '.join(missing)}; the bid has: {', '.join(numbers)}")
    return {k: numbers[text(docs, k)] for k in docs}


class ReferenceFileError(ValueError):
    """The reference set cannot be used: it is not JSON, or it names a document the bid does not have."""


def run(store: Path, bid_id: str, ref_path: str) -> str:
    """The report of a bid's stored matrix against a reference file. Asks no model: the view reads only what is stored.
    Raises FileNotFoundError for a bid or a reference file that is not there, ReferenceFileError for a reference that is no use."""
    bid = Bid(Layout(store), bid_id)
    manifest = bid.manifest()
    try:
        ref = json.loads(Path(ref_path).read_text(encoding="utf-8"))
        if not isinstance(ref, dict):
            raise ValueError("the reference set must be a JSON object")
        docs = documents_of(ref, {d.doc_id: d.no for d in manifest.documents})
    except ValueError as e:
        raise ReferenceFileError(f"{ref_path}: {e}") from None
    view = MatrixService(Scripted()).view(Ledger(bid))
    return report(score(view, ref, docs), ref)


__all__ = ["ReferenceFileError", "Score", "documents_of", "part_map", "report", "resolve", "run", "score", "unit_refs"]
