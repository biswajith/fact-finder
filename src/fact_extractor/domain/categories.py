"""The fact categories and the flags a fact may carry."""

from __future__ import annotations

# post-award: the fact applies only to the bidder who wins (docs/DECISIONS.md 3.3).
# example: a worked example or sample answer; it asks nothing of the bidder (docs/DECISIONS.md 3.16).
FLAGS = ("mandatory", "desirable", "risk", "unclear", "replaced", "post-award", "tentative", "precedence", "both-sides",
         "example")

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
