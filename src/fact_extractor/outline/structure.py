"""The parts of an outline: the buyer's (all of them, or one volume's), the customer's sections, or none."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ..matrix import View
from ..matrix.model import Part
from .errors import OutlineError
from .model import OutlinePart

FORM_BLOCKS = ("return form", "buyer form")


@dataclass(frozen=True)
class Structure:
    parts: tuple[OutlinePart, ...]
    source: str  # "buyer", "customer" or "none"


def form_parts(view: View) -> set[str]:
    """The keys of the parts a form block is placed at (a block of kind return form or buyer form)."""
    return {t for b in view.blocks if b.block.kind in FORM_BLOCKS for t in b.place.targets}


def _part(p: Part, forms: set[str]) -> OutlinePart:
    return OutlinePart(p.key, p.volume, p.label, p.title, "form" if p.key in forms else "section", p.limit, p.cite, p.criteria)


def _volumes(view: View) -> list[str]:
    return list(dict.fromkeys(p.volume for p in view.parts if p.volume))


def _buyer(view: View, volume: str | None) -> Structure:
    if volume is None:
        chosen = view.parts
    else:
        chosen = [p for p in view.parts if p.volume == volume]
        if not chosen:
            have = _volumes(view)
            known = "the buyer's volumes are: " + "; ".join(have) if have else "the buyer's parts name no volume"
            raise OutlineError(f"the buyer has no volume {volume!r}: {known}. Send one of them, or leave volume out for all.")
    forms = form_parts(view)
    return Structure(tuple(_part(p, forms) for p in chosen), "buyer" if chosen else "none")


def _customer(sections: Sequence[str]) -> Structure:
    if not sections:
        raise OutlineError("sections is empty: send at least one section title, or leave sections out.")
    seen: set[str] = set()
    for title in sections:
        if not title.strip():
            raise OutlineError("a section title is empty: send a title for every section. Nothing is dropped or merged.")
        if title in seen:
            raise OutlineError(f"the section title {title!r} is given twice: send each title once. Nothing is dropped or merged.")
        seen.add(title)
    return Structure(tuple(OutlinePart(t, "", t, t, "section", "", "") for t in sections), "customer")


def structure(view: View, *, volume: str | None = None, sections: Sequence[str] | None = None) -> Structure:
    """The outline's parts and where they came from. The customer's sections win over the buyer's parts, and cannot be
    combined with a volume (a volume picks among the buyer's parts). The matrix must be drafted."""
    if not view.blocks:
        raise OutlineError("the compliance matrix is not drafted: draft it first")
    if volume is not None and not volume.strip():
        raise OutlineError("volume is empty: send the name of one of the buyer's volumes, or leave volume out for all.")
    if sections is not None:
        if volume is not None:
            raise OutlineError("volume and sections cannot be sent together: a volume picks among the buyer's parts, and the "
                               "customer's sections replace those parts. Send one of them.")
        return _customer(sections)
    return _buyer(view, volume)
