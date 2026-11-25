"""The fact categories and the flags a fact may carry (spec section 5, prompt 10.1)."""

from __future__ import annotations

# post-award: the fact applies only to the bidder who wins (REVIEW.md, "Before the bid and after award").
FLAGS = ("mandatory", "desirable", "risk", "unclear", "replaced", "post-award", "tentative", "precedence", "both-sides")

CATEGORIES: dict[str, str] = {
    "B": "buyer information",
    "C": "contract details",
    "G": "go/no-go gate",
    "X": "disqualification criterion",
    "D": "date",
    "S": "submission delivery",
    "E": "evaluation criterion",
    "R": "requirement",
    "Q": "contradiction",
    "PRIORITY": "buyer priority",
    "DECIDER": "decider or influencer",
    "BUDGET": "buyer budget",
    "QUESTION": "open question",
    "COMPETITOR": "competitor intelligence",
    "ACTION": "action for our team",
}
