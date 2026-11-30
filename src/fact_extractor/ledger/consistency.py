"""Check a fact the customer or the chat added or edited against the facts already there.

Extracted facts are compared with one another during extraction, and disagreements become conflicts. A fact added later (a
buyer's clarification, an answer, an update) skipped that step, so a moved deadline or a changed limit could sit next to the
RFP's value unnoticed. This closes that gap:

1. The caller picks the related existing facts: the top 8 by the chat's search ranking, with the new fact left out before
   ranking (it matches its own text best and would push its neighbours under the search's relative score cut-off).
2. One Decisions API request asks, per related fact, whether the two give different values or rules for the same thing, so
   that one must be wrong or out of date (a predicate each; `bid.pairs.ask`). Likely means 0.7 or more.
3. Each likely contradiction is raised as a conflict for the customer, with options that carry their changes: the new fact
   applies (the old one is marked replaced), the old one stands (the new one is deleted), or both are true (no change).

An edited fact is checked the same way: changing one statement of a value (a due date) can leave other facts stating the old
one. In the chat the findings go back to the agent, which updates those facts in the same turn or raises a conflict; an edit
made on screen raises a conflict per finding.

Nothing is resolved here. A missing key or a failed call skips the check; the fact stays added.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field

from ..bid.pairs import THRESHOLD, ask
from ..domain.records import Rec, items, text
from ..domain.types import Json
from ..llm import DecisionsClient, OpenAIDecisionsClient

MAX_RELATED = 8

Ranker = Callable[[Rec, int], Awaitable[list[Rec]]]  # (the fact, how many) -> the existing facts closest to it, best first


@dataclass
class Finding:
    fact_id: str
    probability: float


@dataclass
class CheckResult:
    findings: list[Finding] = field(default_factory=list)  # every related fact asked about, with its probability
    conflict_ids: list[str] = field(default_factory=list)  # conflicts raised
    likely: list[Rec] = field(default_factory=list)  # the facts at or above the threshold: fact_id, text, probability
    skipped: str = ""  # why the check did not run, when it did not
    call: Rec | None = None  # the Decisions call: model, input_tokens, seconds (for the session log)

    def record(self) -> Rec:
        out: Rec = {"checked_against": len(self.findings), "conflicts_raised": [*self.conflict_ids]}
        if self.likely and not self.conflict_ids:
            out["may_be_out_of_date"] = [*self.likely]
        if self.skipped:
            out["check_skipped"] = self.skipped
        return out


def options_for(new: Rec, old: Rec, kind: str) -> tuple[list[Rec], str]:
    """The options of the conflict one likely contradiction raises, and the word for what was done to the new fact."""
    verb = "edited" if kind == "edited" else "added"
    note = f"Replaced by {text(new, 'fact_id')}, which the customer {verb}."
    flags: list[Json] = [*sorted({*(f for f in items(old, "flags") if isinstance(f, str)), "replaced"})]
    change: Rec = {"op": "edit", "fact_id": text(old, "fact_id"),
                   "fields": {"flags": flags, "note": f"{text(old, 'note')} {note}".strip()}}
    if kind == "edited":
        return [{"label": "The edited fact is right; mark the other one out of date (replaced)",
                 "text": "The other fact still states what the edit changed; it is kept but marked replaced.", "changes": [change]},
                {"label": "Both are true; keep both as they are", "changes": []}], verb
    return [{"label": "The added fact applies; mark the existing one replaced",
             "text": "The added information supersedes the existing fact, which is kept but marked replaced.", "changes": [change]},
            {"label": "The existing fact stands; remove the added one", "changes": [{"op": "delete", "fact_id": text(new, "fact_id")}]},
            {"label": "Both are true; keep both as they are", "changes": []}], verb


class Checker:
    """Asks the Decisions API about a fact; the client is built on first use, so no key is needed until a check runs."""

    def __init__(self, client: DecisionsClient | None = None, threshold: float = THRESHOLD) -> None:
        self._client = client
        self.threshold = threshold

    def decisions(self) -> DecisionsClient:
        if self._client is None:
            self._client = OpenAIDecisionsClient()
        return self._client

    async def check(self, new: Rec, related: Sequence[Rec]) -> CheckResult:
        """Ask about `related` (existing facts) against `new` (the added or edited fact): every finding, and those at or
        above the threshold in `likely`. Never raises: a failure is reported in `skipped`."""
        result = CheckResult()
        related = [f for f in related if f["fact_id"] != new["fact_id"]][:MAX_RELATED]
        if not related:
            return result
        started = time.monotonic()
        try:
            asked = await ask(self.decisions(), text(new, "text"), related)
        except Exception as e:  # the fact stays added; only the check is lost
            result.skipped = f"{type(e).__name__}: {e}"[:300]
            result.call = {"model": getattr(self._client, "model", ""), "seconds": round(time.monotonic() - started, 3),
                           "error": result.skipped}
            return result
        result.call = {"model": asked.call.model, "seconds": round(time.monotonic() - started, 3),
                       "input_tokens": asked.call.input_tokens}
        result.findings = [Finding(text(f, "fact_id"), asked.probabilities.get(text(f, "fact_id"), 0.0)) for f in related]
        for f, finding in zip(related, result.findings):
            if finding.probability >= self.threshold:
                result.likely.append({"fact_id": f["fact_id"], "text": f["text"], "probability": round(finding.probability, 2)})
        return result


def conflict_text(new: Rec, old: Rec, *, probability: float, kind: str) -> tuple[str, str]:
    """The title and description of the conflict for one likely contradiction."""
    verb = "edited" if kind == "edited" else "added"
    return (f"{verb.capitalize()} fact may contradict an existing one",
            f"The fact just {verb} [{new['fact_id']}] and another fact [{old['fact_id']}] seem to give different "
            f"values or rules for the same thing (checked automatically, {round(probability * 100)}% likely). "
            f"{verb.capitalize()}: {new['text']} Other: {old['text']} Choose which one holds.")


__all__ = ["Checker", "CheckResult", "Finding", "MAX_RELATED", "Ranker", "conflict_text", "options_for"]
