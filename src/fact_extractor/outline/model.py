"""The thing an outline must account for: an item (a requirement, a criterion or a pass/fail condition of the bid).

Pure data. The lists are built from the bid in `lists.py`; the steps of the outline give each item a label and a place.
"""

from __future__ import annotations

from dataclasses import dataclass

LISTS = ("requirement", "criterion", "gate")


@dataclass(frozen=True)
class Item:
    """One thing the outline must account for."""

    key: str  # unique: `row:<matrix row key>`, `fact:<fact ID>`, `criterion:<fact ID>`, `gate:<fact ID>`; a criterion read
    # from the matrix (a bid with no evaluation fact) is `criterion:<words>`
    list: str  # one of LISTS
    ref: str  # the buyer's ID or label; the fact's ID for an item read from a fact
    text: str
    fact_ids: tuple[str, ...]
    units: tuple[str, ...]  # the row's units ("d2:p8.5"); none for an item read from a fact
    priority: str  # "mandatory", "desirable" or ""
    source: str  # "matrix" (a row, or a criterion of a part) or "fact" (a fact no row holds, or a gate)
    places: tuple[str, ...] = ()  # where the compliance matrix places it: part keys, `whole`, `volume:<v>`, `none`; () when it does not
