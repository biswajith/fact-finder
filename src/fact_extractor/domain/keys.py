"""The keys a value is stored under: `thing.attribute`, lowercase words joined by hyphens, and the keys every bid has."""

from __future__ import annotations

import re

# Keys every bid has. A value stated under one of these in the RFP, a call and the team's notes is found
# again by the key alone, with no step that matches documents to each other.
STANDARD_KEYS = (
    "solicitation.number", "proposal.due", "questions.due", "answers.issued", "intent-to-bid.due",
    "pre-proposal-meeting.date", "shortlist.notice-date", "presentations.date", "award.date",
    "contract.start", "contract.term", "contract.renewal-term", "go-live.date", "proposal.validity-period",
    "proposal.page-limit", "proposal.copies", "budget.amount", "payment.terms", "termination.notice-period",
    "warranty.period", "retainage.rate", "liquidated-damages.amount", "performance-bond.amount",
    "bid-bond.amount", "general-liability-insurance.limit", "professional-liability-insurance.limit",
    "cyber-insurance.limit", "price.weight", "buyer.contact",
)

_KEY_PART = re.compile(r"[^a-z0-9]+")


def clean_key(text: str) -> str:
    """A key as stored: `thing.attribute`, lowercase words joined by hyphens. "" when it is not one."""
    parts = [_KEY_PART.sub("-", p.lower()).strip("-") for p in text.strip().strip("`").split(".")]
    return ".".join(parts) if len(parts) >= 2 and all(parts) else ""


__all__ = ["STANDARD_KEYS", "clean_key"]
