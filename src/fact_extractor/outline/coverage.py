"""Counting: what the outline places, what it does not, and the guard that no item is lost on the way."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import replace

from ..domain.records import Rec, number, sub
from .errors import OutlineError
from .model import LISTS, Item, Outline, OutlinePart, is_place

Placement = tuple[Sequence[str], str]  # (places, reason): one or the other


def _is_placed(item: Item, part_keys: Collection[str], volume: str) -> bool:
    return any(is_place(p, part_keys, volume) for p in item.places)


def coverage(items: Sequence[Item], parts: Sequence[OutlinePart], *, volume: str = "") -> Rec:
    """For each list: `total`, `placed` (at least one place of this outline: a part, the whole proposal, a volume, or
    `none`, answered outside the proposal) and `not_placed`; and `forms`, the parts to complete and return."""
    keys = {p.key for p in parts}
    out: Rec = {}
    for name in LISTS:
        mine = [i for i in items if i.list == name]
        placed = sum(_is_placed(i, keys, volume) for i in mine)
        out[name] = {"total": len(mine), "placed": placed, "not_placed": len(mine) - placed}
    out["forms"] = {"total": sum(p.kind == "form" for p in parts)}
    return out


def _count(rec: Rec, name: str, field: str) -> int:
    return number(sub(rec, name), field)


def _check_keys(items: Sequence[Item], listed: Sequence[Item]) -> None:
    seen: set[str] = set()
    for i in items:
        if i.key in seen:
            raise OutlineError(f"the item key {i.key!r} is used twice: every item has one key")
        seen.add(i.key)
    want = {i.key for i in listed}
    lost = [i.key for i in listed if i.key not in seen]
    if lost:
        raise OutlineError(f"{len(lost)} item(s) of the bid's lists are not in the outline: {', '.join(lost[:5])}. Every item must be "
                           "placed or listed as not placed with a reason.")
    extra = [k for k in dict.fromkeys(i.key for i in items) if k not in want]
    if extra:
        raise OutlineError(f"{len(extra)} item(s) in the outline are not in the bid's lists: {', '.join(extra[:5])}")


def _check_places(o: Outline) -> None:
    keys = {p.key for p in o.parts}
    for i in o.items:
        if i.list not in LISTS:
            raise OutlineError(f"item {i.key!r} is in the list {i.list!r}: the lists are {', '.join(LISTS)}")
        bad = [p for p in i.places if not is_place(p, keys, o.volume)]
        if bad:
            raise OutlineError(f"item {i.key!r} is placed at {bad[0]!r}, which is not a part of this outline "
                               f"(its parts: {', '.join(sorted(keys)) or 'none'}), nor the whole proposal, a volume of it or none")


def _check_reasons(o: Outline) -> None:
    by_key = {i.key: i for i in o.items}
    for key, why in o.not_placed.items():
        if key not in by_key:
            raise OutlineError(f"not placed lists {key!r}, which is no item of the outline")
        if not why.strip():
            raise OutlineError(f"item {key!r} is not placed and gives no reason: say why")
        if by_key[key].places:
            raise OutlineError(f"item {key!r} is both placed and listed as not placed: it is one or the other")
    for i in o.items:
        if not i.places and i.key not in o.not_placed:
            raise OutlineError(f"item {i.key!r} is neither placed nor listed as not placed with a reason")


def check(o: Outline, *, listed: Sequence[Item]) -> None:
    """Raise OutlineError unless the outline accounts for every item of `listed` (the lists as the bid gives them, for
    this outline's scope): each item once, each placed at a part of this outline, the whole proposal, a volume or none, or
    in `not_placed` with a reason; and the stored counts are the items' own."""
    _check_keys(o.items, listed)
    _check_places(o)
    _check_reasons(o)
    if o.coverage != coverage(o.items, o.parts, volume=o.volume):
        raise OutlineError("the outline's stored coverage counts are not those of its items: count them again")


def apply_placements(items: Sequence[Item], mapping: Mapping[str, Placement], parts: Sequence[OutlinePart], *,
                     volume: str = "") -> tuple[tuple[Item, ...], dict[str, str]]:
    """Apply `{item key: (places, reason)}` to items not placed yet. An entry gives places (the item is placed by the
    model) or a reason (the item is not placed, and the reason is returned). Refused, naming the entry: an unknown item,
    an item already placed or answered, an unknown or repeated place, an entry with neither places nor reason, or both."""
    by_key = {i.key: i for i in items}
    keys = {p.key for p in parts}
    done: dict[str, Item] = {}
    reasons: dict[str, str] = {}
    for key, (places, reason) in mapping.items():
        _check_entry(by_key.get(key), key, places=places, reason=reason, where=(keys, volume))
        done[key] = replace(by_key[key], places=tuple(places), placed_by="model")
        if reason.strip():
            reasons[key] = reason.strip()
    return tuple(done.get(i.key, i) for i in items), reasons


def _check_entry(item: Item | None, key: str, *, places: Sequence[str], reason: str, where: tuple[Collection[str], str]) -> None:
    if item is None:
        raise OutlineError(f"placement for {key!r}: no such item")
    if item.placed_by:
        raise OutlineError(f"placement for {key!r}: the item is already answered (placed by {item.placed_by}); only items not placed yet take one")
    if not places and not reason.strip():
        raise OutlineError(f"placement for {key!r}: send places, or a reason it is not placed")
    if places and reason.strip():
        raise OutlineError(f"placement for {key!r}: send places or a reason, not both")
    if len(set(places)) != len(places):
        raise OutlineError(f"placement for {key!r}: a place is given twice")
    bad = [p for p in places if not is_place(p, where[0], where[1])]
    if bad:
        raise OutlineError(f"placement for {key!r}: {bad[0]!r} is not a place of this outline (its parts: {', '.join(sorted(where[0])) or 'none'})")
