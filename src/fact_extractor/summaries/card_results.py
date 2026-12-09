"""What was written for each Overview card, kept in the bid's `widgets.json` under `written` (the file name is kept).

One record per card ID: the run that wrote it, why it ran, the answer (the chat's markdown with its `[[table:]]`,
`[[chart:]]`, `[[calendar:]]`, `[[summary:]]` and `[[source:]]` lines), the fact IDs it cites, what its staleness hash was
made from and the hash, the figures in its prose no fact backs, the tool steps, the planning, the times, the error, the cost
and the card's log file (`cards/<card>.jsonl`). Queued and running states are the runner's and are never stored.

A bid's own wording for a system card's prompt is kept in the same entry as `prompt_override`; writing a result keeps it.
Reads and writes hold the bid's lock, as the other stores do. The old widgets code reads and writes the same file for the
`wg_` IDs and leaves other IDs alone until it is removed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

from ..bid.manifest import Bid
from ..domain.records import Rec, recs, strs, sub, text
from ..ledger import BadRequest
from ..store import read_json_or, write_json
from .answer_hash import HashInputs
from .card_defs import SYSTEM_IDS

CARD_ID: Final = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
REASONS: Final = ("after_read", "added", "accepted", "asked", "facts_changed", "documents_changed", "prompt_edited", "by_hand")
MAX_PROMPT: Final = 4000


def log_file(card_id: str) -> str:
    """The card's log file, relative to the bid's folder."""
    return f"cards/{checked_id(card_id)}.jsonl"


def checked_id(card_id: str) -> str:
    if not CARD_ID.fullmatch(card_id):
        raise BadRequest(f"a card ID is lower-case letters, digits and _, starting with a letter, at most 40 long; got {card_id!r}")
    return card_id


@dataclass(frozen=True)
class CardResult:
    """The stored result of one run of one card."""

    run_id: str
    reason: str
    answer: str
    cited: tuple[str, ...]
    inputs: HashInputs
    hash: str
    unchecked: tuple[str, ...] = ()  # figures in the prose that no cited fact states
    steps: tuple[Rec, ...] = ()  # the tool steps, as the chat's log has them
    planning: str = ""
    started_at: str = ""
    finished_at: str = ""
    error: str = ""
    cost: float = 0.0
    log: str = ""

    def __post_init__(self) -> None:
        if self.reason not in REASONS:
            raise ValueError(f"reason {self.reason!r} is not one of {', '.join(REASONS)}")

    def to_json(self) -> Rec:
        return {"run_id": self.run_id, "reason": self.reason, "answer": self.answer, "cited": [*self.cited],
                "inputs": self.inputs.to_json(), "hash": self.hash, "unchecked": [*self.unchecked], "steps": [*self.steps],
                "planning": self.planning, "started_at": self.started_at, "finished_at": self.finished_at,
                "error": self.error, "cost": self.cost, "log": self.log}

    @classmethod
    def from_json(cls, raw: Rec) -> CardResult | None:
        """The result a stored record holds, or None when it holds none (a card only given a prompt override, or a record
        of another shape: written results of the old widgets are not read as answers)."""
        if not text(raw, "run_id") or text(raw, "reason") not in REASONS:
            return None
        cost = raw.get("cost")
        return cls(text(raw, "run_id"), text(raw, "reason"), text(raw, "answer"), tuple(strs(raw, "cited")),
                   HashInputs.from_json(sub(raw, "inputs")), text(raw, "hash"), tuple(strs(raw, "unchecked")),
                   tuple(recs(raw, "steps")), text(raw, "planning"), text(raw, "started_at"), text(raw, "finished_at"),
                   text(raw, "error"), float(cost) if isinstance(cost, (int, float)) and not isinstance(cost, bool) else 0.0,
                   text(raw, "log"))


# --- the file -----------------------------------------------------------------------------------------------


def _read_file(bid: Bid) -> Rec:
    raw = read_json_or(bid.paths.widgets, {})
    return dict(raw) if isinstance(raw, dict) else {}


def _write_file(bid: Bid, data: Rec) -> None:
    write_json(bid.paths.widgets, data, indent=1)  # `own` and `from_library` stay as they were


def read_all(bid: Bid) -> dict[str, CardResult]:
    """Every stored result, by card ID."""
    with bid.lock:
        written = sub(_read_file(bid), "written")
    found = {k: CardResult.from_json(v) for k, v in written.items() if isinstance(v, dict) and CARD_ID.fullmatch(k)}
    return {k: r for k, r in found.items() if r is not None}


def read_result(bid: Bid, card_id: str) -> CardResult | None:
    return read_all(bid).get(checked_id(card_id))


def save_result(bid: Bid, card_id: str, result: CardResult) -> None:
    """Replace the card's result (a prompt override of the card is kept)."""
    checked_id(card_id)
    with bid.lock:
        data = _read_file(bid)
        written = sub(data, "written")
        kept = {k: v for k, v in sub(written, card_id).items() if k == "prompt_override"}
        written[card_id] = {**result.to_json(), **kept}
        data["written"] = written
        _write_file(bid, data)


def clear_result(bid: Bid, card_id: str) -> None:
    """Drop the card's result, keeping a prompt override. A card with no result reads as "not written yet"."""
    checked_id(card_id)
    with bid.lock:
        data = _read_file(bid)
        written = sub(data, "written")
        if card_id not in written:
            return
        kept = {k: v for k, v in sub(written, card_id).items() if k == "prompt_override"}
        if kept:
            written[card_id] = kept
        else:
            del written[card_id]
        data["written"] = written
        _write_file(bid, data)


# --- a bid's own wording of a system card's prompt -----------------------------------------------------------


def prompt_override(bid: Bid, card_id: str) -> str:
    """The bid's own prompt for a system card, or "" when it uses the shipped one."""
    with bid.lock:
        return text(sub(sub(_read_file(bid), "written"), checked_id(card_id)), "prompt_override")


def set_prompt(bid: Bid, card_id: str, prompt: str) -> None:
    """Give a system card the bid's own prompt. Only a system card may be overridden; the prompt is 1 to 4000 characters."""
    if card_id not in SYSTEM_IDS:
        raise BadRequest(f"only a system card ({', '.join(SYSTEM_IDS)}) can have its prompt replaced; {card_id!r} is not one")
    body = prompt.strip()
    if not body or len(body) > MAX_PROMPT:
        raise BadRequest(f"a card's prompt is 1 to {MAX_PROMPT} characters; this one is {len(body)}")
    with bid.lock:
        data = _read_file(bid)
        written = sub(data, "written")
        written[card_id] = {**sub(written, card_id), "prompt_override": body}
        data["written"] = written
        _write_file(bid, data)


def reset_prompt(bid: Bid, card_id: str) -> None:
    """Go back to the shipped prompt (nothing to do when the card has no override)."""
    checked_id(card_id)
    with bid.lock:
        data = _read_file(bid)
        written = sub(data, "written")
        entry = {k: v for k, v in sub(written, card_id).items() if k != "prompt_override"}
        if entry:
            written[card_id] = entry
        else:
            written.pop(card_id, None)
        data["written"] = written
        _write_file(bid, data)
