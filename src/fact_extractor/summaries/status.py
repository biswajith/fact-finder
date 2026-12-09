"""What a built-in card holds, decided in code from its stored rows (the planned Overview, docs/DECISIONS.md 10.11 and 10.12).

A row is **stated** when it was checked against the facts it cites, **unverified** when it cites facts but failed that
check, and **not stated** when it cites none. A card is **usable** unless it was written (it has its time, and no error) and
nothing on it cites a fact, or no fact was read for it. A card not written yet, or whose last write failed, counts as usable:
it is kept, because nothing says it is empty.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ..domain.records import Rec, number, recs, strs, text

STATED, UNVERIFIED, NOT_STATED = "stated", "unverified", "not stated"


@dataclass(frozen=True)
class CardStatus:
    key: str
    written: bool  # it has its generation time and no error
    fact_count: int  # the facts read for the card
    rows: tuple[str, ...]  # the state of each row: stated, unverified or not stated
    usable: bool

    @property
    def stated(self) -> int:
        return self.rows.count(STATED)

    @property
    def cited(self) -> int:
        """The rows that cite a fact: the stated ones and the unverified ones."""
        return self.rows.count(STATED) + self.rows.count(UNVERIFIED)


def row_state(row: Rec) -> str:
    if not strs(row, "fact_ids"):
        return NOT_STATED
    return STATED if row.get("checked") is True else UNVERIFIED


def status_of(section: Rec) -> CardStatus:
    """The status of one section, from its view (`SummaryService.sections`)."""
    written = bool(text(section, "generated_at")) and not text(section, "error")
    rows = tuple(row_state(r) for r in recs(section, "rows"))
    facts = number(section, "fact_count")
    empty = written and (facts == 0 or all(s == NOT_STATED for s in rows))
    return CardStatus(text(section, "key"), written, facts, rows, usable=not empty)


def statuses(sections: Sequence[Rec]) -> dict[str, CardStatus]:
    return {text(s, "key"): status_of(s) for s in sections}
