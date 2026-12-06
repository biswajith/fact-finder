"""The maps of a bid's read documents, by document number."""

from __future__ import annotations

from ..bid.manifest import Bid
from ..bid.stored import units_by_no
from .document_map import DocumentMap, build_map


def bid_maps(bid: Bid) -> dict[int, DocumentMap]:
    """The map of each document of the bid that has stored units, keyed by its number; a document not read has none."""
    units = units_by_no(bid)
    return {d.no: build_map(u) for d in bid.manifest().documents if (u := units(d.no))}
