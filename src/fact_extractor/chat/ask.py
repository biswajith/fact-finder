"""The card the chat asks with (DECISIONS 9.40): the options of a question as buttons, and the customer's click coming back.

The model names the options by ID (a value key or a fact ID); code writes every label here from the stored value or fact, so a
choice cannot be dropped, reworded or made up. The card is stored on the reply as `ask`:

    {"ask_id": "a_1b2c3d4e", "question": "...", "kind": "value" | "fact",
     "options": [{"id": "go-live.date", "label": "Go-live date: 2027-03-01 (Dates, 1. Introduction)", "detail": "..."}]}

"None of these" is not an option here: the card always draws it, and it only puts the cursor in the message box.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ..domain.records import Rec, recs, strs, sub, text
from ..domain.types import Json
from ..ledger import BadRequest, Ledger, State, entries
from ..ledger.brief import brief, stored_suggestions
from ..ledger.clash import checked_picks, clash_sentence
from ..text.templates import fill, load_sections
from .tools_read import section_of

DETAIL_CHARS = 120  # characters of a fact's text a label or detail keeps
SAFETY_QUESTION = "Which value did you mean to change?"  # asked by code when set_value refused as Ambiguous and the model did not ask


@dataclass(frozen=True)
class Choice:
    """The click on a card: which question (`ask_id`) and which option (its `id`)."""

    ask_id: str
    option: str


@dataclass(frozen=True)
class OutlineChoice:
    """The click on a button of an open question of a stored outline: the outline, the question's `finding` and the option's key."""

    outline_id: str
    finding: str
    option: str


@dataclass(frozen=True)
class ConflictChoice:
    """The picks of a conflict that clash, handed to the chat to talk through: the conflict, the options picked, the own words if any."""

    conflict_id: str
    options: tuple[int, ...]
    words: str | None


@dataclass(frozen=True)
class ConflictTalk:
    """A conflict the customer talks over with the chat: which, and the index of the suggested answer they clicked (none: their own words)."""

    conflict_id: str
    suggestion: int | None


def conflict_talk(ledger: Ledger, click: ConflictTalk) -> tuple[Rec, Rec, list[Rec]]:
    """A talk about a conflict, checked: the conflict, its brief (every source in full) and the suggestions it has now. BadRequest, with what was
    wrong, for a conflict that is missing or not open, or a suggestion index outside the suggestions."""
    state = ledger.state()
    conflict = state.conflict(click.conflict_id)
    if conflict is None:
        raise BadRequest(f"no conflict {click.conflict_id}")
    if conflict["status"] != "open":
        raise BadRequest(f"conflict {click.conflict_id} is not open: reopen it to talk about it")
    made = brief(ledger, conflict)
    suggestions = stored_suggestions(ledger, made)
    if click.suggestion is not None and not 0 <= click.suggestion < len(suggestions):
        raise BadRequest(f"suggestion must be between 0 and {len(suggestions) - 1}" if suggestions else "the conflict has no suggestions")
    return conflict, made, suggestions


def conflict_clash(state: State, click: ConflictChoice) -> tuple[Rec, str]:
    """A handover of picks, checked: the conflict and the clashes in words. BadRequest, with what was wrong, for a conflict that is
    missing or already resolved, fewer than two picks, a bad pick, or picks that do not clash (then they are answered, not talked over)."""
    conflict = state.conflict(click.conflict_id)
    if conflict is None:
        raise BadRequest(f"no conflict {click.conflict_id}")
    if conflict["status"] == "resolved":
        raise BadRequest(f"conflict {click.conflict_id} is already resolved: reopen it to answer it again")
    if len(click.options) < 2:
        raise BadRequest("conflict_choice needs at least two options that clash")
    found = checked_picks(conflict, list(click.options))
    if not found:
        raise BadRequest("these options do not clash: answer the conflict with them instead")
    return conflict, clash_sentence(conflict, found)


def cut(t: str, chars: int = DETAIL_CHARS) -> str:
    """The text on one line, at most `chars` characters, with … where it was cut."""
    one = " ".join(t.split())
    return one if len(one) <= chars else one[: chars - 1].rstrip() + "…"


def key_in_words(key: str) -> str:
    """`go-live.date` as "Go live date"."""
    words = key.replace(".", " ").replace("-", " ")
    return words[:1].upper() + words[1:]


def _fact_section(state: State, fact_id: str) -> str:
    f = state.get(fact_id)
    return section_of(f)[1] if f is not None else ""


def value_option(state: State, v: Rec) -> Rec:
    """A keyed value as a button: its key in words, its current value and where it comes from (the section of its first fact);
    the detail is the text of that fact."""
    ids = strs(v, "fact_ids")
    section = _fact_section(state, ids[0]) if ids else ""
    first = state.get(ids[0]) if ids else None
    label = f"{key_in_words(text(v, 'key'))}: {text(v, 'value')}" + (f" ({section})" if section else "")
    return {"id": text(v, "key"), "label": label, "detail": cut(text(first, "text")) if first is not None else ""}


def fact_option(state: State, f: Rec) -> Rec:
    """A fact as a button: its text; the detail is its section."""
    return {"id": text(f, "fact_id"), "label": cut(text(f, "text")), "detail": section_of(f)[1]}


def build(state: State, *, question: str, kind: str, ids: Sequence[str]) -> Rec:
    """The card for `ids` (checked: each is a value key, or a fact ID, as `kind` says)."""
    options: list[Json] = []
    for i in ids:
        row = state.value(i) if kind == "value" else state.get(i)
        assert row is not None, f"{i} is not a {kind}"
        options.append(value_option(state, row) if kind == "value" else fact_option(state, row))
    return {"ask_id": entries.new_id("a_"), "question": question, "kind": kind, "options": options}


def safety_card(state: State, keys: Sequence[str]) -> Rec | None:
    """The card code asks with when set_value refused as Ambiguous and the turn ended with no ask: the refused keys that
    still exist. None when fewer than two are left (nothing to choose between)."""
    known = [k for k in dict.fromkeys(keys) if state.value(k) is not None]
    return build(state, question=SAFETY_QUESTION, kind="value", ids=known) if len(known) >= 2 else None


RULE_PREFIX = "rule:"  # the id of the option that is a company rule; no value key or fact ID starts so
_RULE_ASK = load_sections("fact_extractor.chat", "prompts/rule-ask.md",
                          names=("value", "fact", "rule_option", "rule_detail", "own_value", "own_fact", "picked_rule"),
                          slots={"rule_option": ("rule",), "own_value": ("label",), "own_fact": ("label",), "picked_rule": ("label",)})


def rule_card(state: State, target: str, conflict: Rec) -> Rec | None:
    """The card code asks with when a change to a value (a key) or a fact was refused because it is the subject of an open company-rule
    conflict: two buttons, our company rule (changed only on the Company rules page) and the bid's own value or fact. None when the
    target is gone."""
    rule = sub(conflict, "rule")
    value = state.value(target)
    fact = None if value is not None else state.get(target)
    if value is None and fact is None:
        return None
    kind = "value" if value is not None else "fact"
    own = value_option(state, value) if value is not None else fact_option(state, fact or {})
    own = {**own, "label": fill(_RULE_ASK["own_value" if kind == "value" else "own_fact"], label=text(own, "label"))}
    mine = {"id": RULE_PREFIX + (text(rule, "id") or text(conflict, "id")), "label": fill(_RULE_ASK["rule_option"], rule=text(rule, "name") or text(rule, "id")),
            "detail": _RULE_ASK["rule_detail"]}
    return {"ask_id": entries.new_id("a_"), "question": _RULE_ASK[kind], "kind": kind, "options": [dict(mine), dict(own)]}


def is_rule_card(ask: Rec) -> bool:
    """Whether a stored card is the one `rule_card` asks with."""
    return any(text(o, "id").startswith(RULE_PREFIX) for o in recs(ask, "options"))


def picked_rule_prompt(option: Rec) -> str:
    """What the answer is sent when the customer picked our company rule on that card."""
    return fill(_RULE_ASK["picked_rule"], label=text(option, "label"))


def find_choice(stored: Sequence[Rec], choice: Choice) -> tuple[Rec, Rec]:
    """The card a click answers, and the option clicked. The card must be on the last stored message, and the option one of
    its own; anything else is a `BadRequest` that says which."""
    last = stored[-1] if stored else {}
    ask = last.get("ask") if last.get("role") == "assistant" else None
    if not isinstance(ask, dict):
        raise BadRequest(f"choice.ask_id: no question {choice.ask_id} is waiting; the last reply asked nothing with choices")
    if text(ask, "ask_id") != choice.ask_id:
        raise BadRequest(f"choice.ask_id: no question {choice.ask_id} is waiting; the question waiting is {text(ask, 'ask_id')}")
    options = recs(ask, "options")
    picked = next((o for o in options if text(o, "id") == choice.option), None)
    if picked is None:
        raise BadRequest(f"choice.option: {choice.option} is not an option of question {choice.ask_id}; "
                         f"the options are: {', '.join(text(o, 'id') for o in options)}")
    return ask, picked
