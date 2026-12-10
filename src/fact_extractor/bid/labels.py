"""Short names for the documents of a bid ("RFP", "Addendum 1", "Call 24 Jul", "Deal notes").

The document ID stays the key every record uses. The label is what a person reads: conflict titles, option text and
citations name a document by it. The server proposes one from the file name and the kind of document; the user may change it.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from ..domain.errors import Refused

if TYPE_CHECKING:
    from .manifest import BidDocument

MAX_LABEL = 40
_STEM_WIDTH = 28
_NUMBERED = {"change-addendum": "Addendum", "qa-addendum": "Addendum"}
_PLAIN = {"rfp": "RFP", "reissued-rfp": "RFP reissue", "deal-notes": "Deal notes"}


def _day_month(iso: str | None) -> str:
    try:
        return datetime.strptime(iso or "", "%Y-%m-%d").strftime("%d %b").lstrip("0")
    except ValueError:
        return ""


def _stem(file_name: str) -> str:
    stem = " ".join(re.split(r"[\s_]+", Path(file_name).stem.strip())) or "Document"
    return stem if len(stem) <= _STEM_WIDTH else stem[: _STEM_WIDTH - 1].rstrip() + "…"


def base_label(doc: BidDocument) -> str:
    """The label a document of this kind gets before it is made unique among the bid's documents."""
    if doc.playbook in _PLAIN:
        return _PLAIN[doc.playbook]
    if doc.playbook in _NUMBERED:
        return f"{_NUMBERED[doc.playbook]} {doc.issue_number}" if doc.issue_number else _NUMBERED[doc.playbook]
    if doc.playbook == "call-transcript":
        return f"Call {_day_month(doc.issue_date)}".strip()
    return _stem(doc.file_name)


def unique(label: str, taken: Iterable[str]) -> str:
    """`label`, or `label 2`, `label 3` ... when another document already has it."""
    used = set(taken)
    found, n = label, 1
    while found in used:
        n += 1
        found = f"{label} {n}"
    return found


def default_label(doc: BidDocument, others: Iterable[BidDocument]) -> str:
    """The label the server proposes for `doc`, unique among `others` (the other documents of the bid)."""
    base = base_label(doc)
    return unique(base, (o.label for o in others if o.no != doc.no and o.label))


def is_default(doc: BidDocument, others: Iterable[BidDocument]) -> bool:
    """Whether the document still has a label the server proposed (so a change of its kind may propose a new one): the label
    for its kind, with or without the number that made it unique. Files added together are proposed a label before the
    others' types are known, so the number is not always the one `default_label` gives now."""
    base = base_label(doc)
    return not doc.label or doc.label == default_label(doc, others) or re.fullmatch(rf"{re.escape(base)}( \d+)?", doc.label) is not None


def name_of(doc: BidDocument) -> str:
    """What a person reads for the document: its label, or its ID for a bid from before labels."""
    return doc.label or doc.doc_id


def clean(value: object) -> str:
    """A label the user typed: one line, trimmed. Raises ValueError when it is empty or too long."""
    label = " ".join(str(value).split())
    if not label:
        raise Refused("the label cannot be empty")
    if len(label) > MAX_LABEL:
        raise Refused(f"the label is at most {MAX_LABEL} characters")
    return label


def fill(documents: list[BidDocument]) -> None:
    """Give every document that has no label the one the server proposes (a bid made before labels existed)."""
    for d in documents:
        if not d.label:
            d.label = default_label(d, documents)
