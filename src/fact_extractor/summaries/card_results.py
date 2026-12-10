"""What was written for each Overview card, kept in the bid's `widgets.json` under `written` (the file name is kept).

One record per card ID: the run that wrote it, why it ran, the answer (the chat's markdown with its `[[table:]]`,
`[[chart:]]`, `[[calendar:]]`, `[[summary:]]` and `[[source:]]` lines), the fact IDs it cites, what its staleness hash was
made from and the hash, the figures in its prose no fact backs, the tool steps, the planning, the times, the error, the cost
and the card's log file (`cards/<card>.jsonl`). Queued and running states are the runner's and are never stored.

The cards a bid has beyond the shipped ones (a reader's, one the chat added) are kept in the same file under `cards`: title, prompt,
kind. `cards_of` is the bid's cards in order: the eight system ones (with the bid's own prompt when it has one), the stored ones, and
the outline mirror card.

A bid's own wording for a system card's prompt is kept in the same entry as `prompt_override`; writing a result keeps it.
Reads and writes hold the bid's lock, as the other stores do. A record of the older widgets (`own`, `from_library`, a `written`
entry with a `wg_` ID) is never read; the file keeps those keys as they were.
"""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass, replace
from typing import Final

from ..bid.manifest import Bid
from ..domain.records import Rec, recs, strs, sub, text
from ..ledger import BadRequest
from ..store import read_json_or, write_json
from .answer_hash import HashInputs
from .card_defs import OUTLINE, OUTLINE_ID, SYSTEM, SYSTEM_IDS, CardDef

CARD_ID: Final = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
REASONS: Final = ("after_read", "added", "accepted", "asked", "facts_changed", "documents_changed", "prompt_edited", "by_hand",
           "conflict_answered", "facts_added")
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
    conflict_id: str = ""  # reason `conflict_answered`: the conflict whose answer (or take back) made this answer stale
    conflict_title: str = ""  # its title, as it was when the card was queued

    def __post_init__(self) -> None:
        if self.reason not in REASONS:
            raise ValueError(f"reason {self.reason!r} is not one of {', '.join(REASONS)}")

    def to_json(self) -> Rec:
        return {"run_id": self.run_id, "reason": self.reason, "answer": self.answer, "cited": [*self.cited],
                "inputs": self.inputs.to_json(), "hash": self.hash, "unchecked": [*self.unchecked], "steps": [*self.steps],
                "planning": self.planning, "started_at": self.started_at, "finished_at": self.finished_at,
                "error": self.error, "cost": self.cost, "log": self.log, "conflict_id": self.conflict_id,
                "conflict_title": self.conflict_title}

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
                   text(raw, "log"), text(raw, "conflict_id"), text(raw, "conflict_title"))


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


# --- the cards of a bid -------------------------------------------------------------------------------------

MAX_TITLE: Final = 80
STORED_KINDS: Final = ("reader", "chat", "pinned", "suggested")


def _stored_card(card_id: str, raw: Rec) -> CardDef | None:
    kind, prompt = text(raw, "kind"), text(raw, "prompt")
    version = raw.get("version")
    if kind not in STORED_KINDS or not prompt:
        return None
    return CardDef(card_id, text(raw, "title") or card_id, version if isinstance(version, int) else 1, kind, prompt=prompt)


def cards_of(bid: Bid) -> list[CardDef]:
    """Every card of the bid in order: the system cards with the bid's prompt when it has its own, the cards added to the bid, and
    the outline card (a mirror: never run)."""
    with bid.lock:
        data = _read_file(bid)
    written, stored = sub(data, "written"), sub(data, "cards")
    system = [replace(c, prompt=text(sub(written, c.id), "prompt_override") or c.prompt) for c in SYSTEM]
    added = [c for k, v in stored.items() if isinstance(v, dict) and CARD_ID.fullmatch(k) and (c := _stored_card(k, v)) is not None]
    return [*system, *added, OUTLINE]


def card_of(bid: Bid, card_id: str) -> CardDef | None:
    return next((c for c in cards_of(bid) if c.id == card_id), None)


def _checked_title(title: str) -> str:
    clean = " ".join(title.split())
    if not clean or len(clean) > MAX_TITLE:
        raise BadRequest(f"a card's title is 1 to {MAX_TITLE} characters; this one is {len(clean)}")
    return clean


def _checked_prompt(prompt: str) -> str:
    body = prompt.strip()
    if not body or len(body) > MAX_PROMPT:
        raise BadRequest(f"a card's prompt is 1 to {MAX_PROMPT} characters; this one is {len(body)}")
    return body


def add_card(bid: Bid, title: str, prompt: str, *, kind: str = "reader", card_id: str = "") -> CardDef:
    """Add a card to the bid: a title and a prompt. `card_id` is for a shipped suggestion being accepted (it keeps its ID); a new card
    gets a made-up one. A card the bid already has is refused."""
    if kind not in STORED_KINDS:
        raise BadRequest(f"a card added to a bid is of kind {', '.join(STORED_KINDS)}, not {kind!r}")
    card = CardDef(checked_id(card_id) if card_id else f"rc_{secrets.token_hex(4)}", _checked_title(title), 1, kind,
                   prompt=_checked_prompt(prompt))
    if card_of(bid, card.id) is not None:
        raise BadRequest(f"the bid already has a card {card.id}")
    with bid.lock:
        data = _read_file(bid)
        stored = sub(data, "cards")
        stored[card.id] = {"title": card.title, "prompt": card.prompt, "kind": card.kind, "version": card.version}
        data["cards"] = stored
        _write_file(bid, data)
    return card


def edit_card(bid: Bid, card_id: str, *, title: str | None = None, prompt: str | None = None) -> None:
    """Change an added card's title or prompt. A system card has no title to change: its prompt is replaced with `set_prompt`."""
    with bid.lock:
        data = _read_file(bid)
        stored = sub(data, "cards")
        raw = sub(stored, checked_id(card_id))
        if not raw:
            raise BadRequest(f"{card_id!r} is not a card added to this bid; only those can be edited (a system card's prompt is replaced)")
        if title is not None:
            raw["title"] = _checked_title(title)
        if prompt is not None:
            raw["prompt"] = _checked_prompt(prompt)
        stored[card_id] = raw
        data["cards"] = stored
        _write_file(bid, data)


def outline_on(bid: Bid) -> bool:
    """Whether the bid's Overview has the Response outline card: it is listed with the cards always, and is placed on the Overview only
    once it is added (`add_outline`)."""
    with bid.lock:
        return OUTLINE_ID in sub(_read_file(bid), "cards")


def add_outline(bid: Bid) -> CardDef:
    """Put the Response outline card (a mirror, never run) on the bid's Overview. Refused when it is there already."""
    with bid.lock:
        data = _read_file(bid)
        stored = sub(data, "cards")
        if OUTLINE_ID in stored:
            raise BadRequest(f"the Overview already has the {OUTLINE.title} card")
        stored[OUTLINE_ID] = {"title": OUTLINE.title, "kind": OUTLINE.kind, "shape": OUTLINE.shape, "version": OUTLINE.version}
        data["cards"] = stored
        _write_file(bid, data)
    return OUTLINE


def remove_outline(bid: Bid) -> None:
    """Take the Response outline card off the bid's Overview (it comes back with `add_outline`)."""
    with bid.lock:
        data = _read_file(bid)
        stored = sub(data, "cards")
        if OUTLINE_ID not in stored:
            raise BadRequest(f"the Overview has no {OUTLINE.title} card")
        del stored[OUTLINE_ID]
        data["cards"] = stored
        _write_file(bid, data)


def delete_card(bid: Bid, card_id: str) -> None:
    """Remove an added card and what was written for it. A system card cannot be deleted, and the outline card is taken off with `remove_outline`."""
    if checked_id(card_id) in (*SYSTEM_IDS, OUTLINE_ID):
        raise BadRequest(f"{card_id!r} is a system card and cannot be deleted (hide it instead)")
    with bid.lock:
        data = _read_file(bid)
        stored = sub(data, "cards")
        if card_id not in stored:
            raise BadRequest(f"{card_id!r} is not a card added to this bid")
        del stored[card_id]
        data["cards"] = stored
        _write_file(bid, data)
    clear_result(bid, card_id)
