"""What a document's `facts.json` holds for one fact, as `extract/facts.py` writes it (`FactRecord.to_json`).

Documentation the tests enforce (tests/foundation/test_stored_fact.py); nothing reads or validates facts through it yet.
The facts of a bid's `build/facts.json` and the ledger's state add more fields (`doc_no`, `relations`, `stale`, ...): not here.
"""

from typing import NotRequired, TypedDict


class Citation(TypedDict):
    """A unit as a fact cites it (`extract.facts.citation`): where it stands and the words as written."""

    doc_id: str
    id: str
    page: int
    page_label: str
    section: str
    text: str
    bbox: list[float] | None
    speaker: NotRequired[str]  # only when the unit has a speaker
    side: NotRequired[str]  # only when the unit has a side


class Side(TypedDict):
    """One position of a contradiction: its words and the IDs of the units (of the fact's citations) that state it."""

    text: str
    ids: list[str]


class ExtractedFact(TypedDict):
    """One fact as an extraction stores it."""

    fact_id: str
    deal_id: str
    doc_id: str
    run_id: str
    category: str
    also: str | None
    text: str
    text_from: str  # "model" (the statement) or "rfp" (the source's own words)
    source_text: str
    citations: list[Citation]
    unresolved_ids: list[str]
    flags: list[str]
    note: str
    status: str
    votes: list[str]
    agreement: str
    origin: str  # LABEL for a coded unit; CHECK, XREF or CHECK,XREF for a contradiction
    problems: list[str]
    conflicts: list[str]
    group_id: str
    group_kind: str
    group_title: str
    key: NotRequired[str]  # key, value, key_votes and playbook: only on a coded unit
    value: NotRequired[str]
    key_votes: NotRequired[list[str]]
    playbook: NotRequired[str]
    mentions: NotRequired[list[str]]  # only when there are some
    uses: NotRequired[list[Citation]]  # only when there are some
    sides: NotRequired[list["Side"]]  # a contradiction's positions; only when there are some (a reading made before sides has none)


class OlderExtractedFact(ExtractedFact, total=False):
    """A fact an older reading stored (DECISIONS 15.10): still loads, today's code no longer writes these fields."""

    level: int
    source_call: str
