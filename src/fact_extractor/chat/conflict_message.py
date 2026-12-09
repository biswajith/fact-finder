"""What the conflict-decision run is told (F10, DECISIONS 9.52): written by code from the conflict and the customer's answer, with no
model. `message` lists the conflict, each source, the answers picked with the changes the code already made for them, and the
customer's own words; `closing` reads the last line of the run's reply."""

from __future__ import annotations

from collections.abc import Sequence

from ..domain import words
from ..domain.records import Rec, recs, text

APPLIED = "APPLIED"
NOT_APPLIED = "NOT APPLIED:"
MALFORMED = "MALFORMED:"  # what the reason starts with when the last line was not a closing line: the run failed, it did not decline
ENDING = f"Your last line must be exactly {APPLIED} or {NOT_APPLIED} <reason>."
NO_WORDS = "The customer gave no words of their own."
NO_PICKS = "The customer picked no answer; they answered in their own words alone."


def _source(s: Rec) -> str:
    where = ", ".join(x for x in (text(s, "doc_label"), f"page {text(s, 'page')}" if text(s, "page") else "") if x)
    said = f" ({text(s, 'said')})" if text(s, "said") else ""
    return f'- [{text(s, "fact_id")}] {where}{said}: "{text(s, "text")}"'


def change_line(change: Rec) -> str:
    """One change the code made, concretely: what was set, edited or deleted, by key or fact ID."""
    op, fact = text(change, "op"), text(change, "fact_id")
    if op == "set_value":
        return f'set the value "{text(change, "key")}" to "{text(change, "value")}"'
    if op == "retire":
        return f'retired the bid team\'s value "{text(change, "key")}", which follows the documents again'
    if op == "delete":
        return f"deleted fact [{fact}]"
    if change.get("add_flag"):
        return f'marked fact [{fact}] as {text(change, "add_flag")}'
    fields = change.get("fields")
    shown = ", ".join(f'{k} = "{v}"' for k, v in fields.items()) if isinstance(fields, dict) else ""
    return f"edited fact [{fact}]" + (f" ({shown})" if shown else "")


def _pick(option: Rec) -> str:
    head = f'- "{text(option, "label")}"' + (f": {text(option, 'text')}" if text(option, "text") else "")
    changes = recs(option, "changes")
    done = "; ".join(change_line(c) for c in changes)
    return f"{head}\n  The code already {done}." if done else f"{head}\n  The code changed nothing for this answer."


def message(conflict: Rec, sources: Sequence[Rec], *, picks: Sequence[int], own_words: str | None) -> str:
    """The user message of the run. `sources` are the conflict's facts as the card shows them (`ledger.voices.sources`); `picks`
    are the indexes of the options picked (none when the customer answered in their own words alone)."""
    options = recs(conflict, "options")
    lines = [f'Conflict {text(conflict, "id")}: {text(conflict, "title")}', f"Question it asks: {words.origin_question(text(conflict, 'origin'))}"]
    if text(conflict, "description"):
        lines.append(text(conflict, "description"))
    lines += ["", "Where each side comes from:", *([_source(s) for s in sources] or ["- (none of its facts is still in the bid)"]), ""]
    lines += ["The customer picked:", *([_pick(options[i]) for i in picks] or [NO_PICKS]), ""]
    given = (own_words or "").strip()
    lines += [f'Their own words: "{given}"' if given else NO_WORDS, "", ENDING]
    return "\n".join(lines)


def closing(reply: str) -> tuple[bool, str]:
    """Read the last line of the run's reply: (True, "") for `APPLIED`, (False, reason) for `NOT APPLIED: <reason>`. Any other last
    line, a missing reason or an empty reply is a failure, and the reason says what was wrong (it starts with `MALFORMED`)."""
    lines = [x.strip() for x in reply.strip().splitlines() if x.strip()]
    if not lines:
        return False, f"{MALFORMED} the reply was empty"
    last = lines[-1]
    if last == APPLIED:
        return True, ""
    if last.startswith(NOT_APPLIED):
        reason = last[len(NOT_APPLIED):].strip()
        return (False, reason) if reason else (False, f"{MALFORMED} the last line gave no reason after {NOT_APPLIED}")
    return False, f"{MALFORMED} the last line was not {APPLIED} or {NOT_APPLIED} <reason>: {last[:120]}"


def malformed(reason: str) -> bool:
    """Whether `closing` failed to read a closing line (as against a run that said NOT APPLIED)."""
    return reason.startswith(MALFORMED)
