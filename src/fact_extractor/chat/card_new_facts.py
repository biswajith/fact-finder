"""Which cards a fact the team added should be written again for.

A card goes stale only when a fact it cites changes, so a fact added after its answer was written reaches no card.
Once the bid is quiet the card runner asks the Decisions API one question per written card: does any of the new
facts belong in this card's answer? A card at or above `REWRITE_AT` is queued for the reason `facts_added`. Every
request is kept, one line each, in `cards/_new_facts.jsonl` under the bid's folder (the facts asked about, each
card's probability, the cards queued, the call, or the error): a pair of card and fact that was answered is not
asked again; a failed request records no answer, so it is asked again the next time the bid changes.

`REWRITE_AT` is unmeasured. It is low on purpose: a card written again for nothing costs one card run, a card left
out stays wrong with nothing on the page to say so.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence, Set
from dataclasses import dataclass
from typing import Final

from ..bid.manifest import Bid
from ..domain.categories import CATEGORIES
from ..domain.ledger import undone_ids
from ..domain.records import Rec, flag, strs, sub, text
from ..ledger import Ledger
from ..ledger.entries import now
from ..llm import DecisionCall, DecisionsClient
from ..store import append_jsonl, read_jsonl
from ..summaries.card_defs import CardDef
from ..summaries.card_results import CardResult
from ..text.templates import fill, load

REWRITE_AT: Final = 0.3
LOG: Final = "cards/_new_facts.jsonl"  # a card ID starts with a letter (card_results.CARD_ID), so no card's log has this name
INSTRUCTIONS = load("fact_extractor.chat", "prompts/card-new-facts.md", slots=("title", "prompt"))


@dataclass(frozen=True)
class Asked:
    probabilities: dict[str, float]  # card ID -> probability that a new fact belongs in its answer
    call: DecisionCall


def added_facts(ledger: Ledger) -> dict[str, str]:
    """fact ID -> when it was added, for every fact the team added that is in force (not deleted, its `add` not undone).
    The time is the `add` entry's `at`, written as `bid.manifest.stamp` writes `CardResult.started_at`, so the two compare as strings."""
    log = ledger.log()
    gone = undone_ids(log)
    live = {text(f, "fact_id") for f in ledger.state().facts if f.get("origin") == "user" and not flag(f, "deleted")}
    return {text(e, "fact_id"): text(e, "at") for e in log
            if e.get("op") == "add" and text(e, "id") not in gone and text(e, "fact_id") in live}


def waiting(card: CardDef, result: CardResult, added: Mapping[str, str], *, judged: Set[str]) -> list[str]:
    """The added facts this card's answer has not seen: added at or after the run started (`started_at`: a fact added
    during the run may have been missed), not cited by the answer, and not yet answered for this card."""
    return [i for i, at in added.items() if at >= result.started_at and i not in result.cited and i not in judged]


def judged(bid: Bid) -> dict[str, set[str]]:
    """card ID -> the fact IDs already answered for it, from the log (lines with an error answer nothing)."""
    out: dict[str, set[str]] = {}
    for line in read_jsonl(bid.folder / LOG, strict=False):
        if not isinstance(line, dict) or line.get("error"):
            continue
        for card_id in sub(line, "cards"):
            out.setdefault(card_id, set()).update(strs(line, "facts"))
    return out


def _line(fact: Rec) -> str:
    category = text(fact, "category")
    return f"NEW FACT {text(fact, 'fact_id')} ({CATEGORIES.get(category, category)}): {' '.join(text(fact, 'text').split())}"


async def ask(client: DecisionsClient, facts: Sequence[Rec], cards: Sequence[CardDef]) -> Asked:
    """One Decisions request: the new facts as the input, one predicate per card."""
    questions = {c.id: fill(INSTRUCTIONS, title=c.title, prompt=c.prompt) for c in cards}
    got = await client.predicates(["\n".join(_line(f) for f in facts)], questions)
    return Asked({c.id: got.probabilities[c.id] for c in cards if c.id in got.probabilities}, got.call)


def rewrite(asked: Asked) -> list[str]:
    """The cards at or above `REWRITE_AT`."""
    return [i for i, p in asked.probabilities.items() if p >= REWRITE_AT]


def keep(bid: Bid, *, facts: Sequence[str], asked: Asked | None, queued: Sequence[str], error: str = "") -> None:
    """Append one line to the log (nothing for a bid whose folder is gone)."""
    if not bid.folder.is_dir():
        return
    call = asked.call if asked else None
    append_jsonl(bid.folder / LOG, {
        "at": now(), "facts": [*facts], "cards": dict(asked.probabilities) if asked else {}, "queued": [*queued],
        "threshold": REWRITE_AT,
        "call": {"model": call.model, "seconds": call.seconds, "input_tokens": call.input_tokens,
                 "output_tokens": call.output_tokens} if call else {},
        "error": error})


def groups(todo: Mapping[str, Sequence[str]]) -> list[tuple[tuple[str, ...], list[str]]]:
    """The cards grouped by the set of facts each has not seen: (fact IDs, card IDs), in the order the cards come."""
    out: dict[tuple[str, ...], list[str]] = {}
    for card_id, ids in todo.items():
        out.setdefault(tuple(ids), []).append(card_id)
    return list(out.items())
