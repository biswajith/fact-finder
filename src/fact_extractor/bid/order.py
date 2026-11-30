"""The order documents were issued in, and what each document is to the bid (its role and authority)."""

from __future__ import annotations

from .. import playbooks
from .manifest import BidDocument, Manifest

NO_DATE = "9999-12-31"  # a document with no date sorts after the dated ones


def role(doc: BidDocument) -> str:
    """base, change or context; empty for a playbook that does not exist."""
    try:
        return playbooks.load(doc.playbook).role
    except ValueError:
        return ""


def authority(doc: BidDocument) -> str:
    try:
        return playbooks.load(doc.playbook).authority
    except ValueError:
        return ""


def _by_date(doc: BidDocument) -> tuple[str, int, int]:
    none = "0000-00-00" if role(doc) == "base" else NO_DATE
    return (doc.issue_date or none, doc.issue_number or 0, doc.no)


def _by_number(doc: BidDocument) -> tuple[int, str, int]:
    return (doc.issue_number or 0, doc.issue_date or NO_DATE, doc.no)


def issue_order(manifest: Manifest) -> list[BidDocument]:
    """The documents in the order they were issued, never in the order they were uploaded: by date, then issue number,
    then upload number. Among the change documents (addenda) the issue number comes before the date, because a later
    addendum that carries an earlier date still applies after the one before it. A base document with no date comes
    first; any other with none, last."""
    ordered = sorted(manifest.documents, key=_by_date)
    slots = [i for i, d in enumerate(ordered) if role(d) == "change"]
    for i, d in zip(slots, sorted((ordered[i] for i in slots), key=_by_number)):
        ordered[i] = d
    return ordered
