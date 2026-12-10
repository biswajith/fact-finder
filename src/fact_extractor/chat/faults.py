"""Fault flags: the chat's own record of the turns that went wrong, found by code at the end of every turn (no model is called).

A flag is a `fault` event in the session log, one for each problem found, with a `kind`, a `detail` in plain words and the IDs
that prove it. It never changes what the chat does or shows; the Developer page and the diagnostic guide read it. It is a flag,
not a verdict: a rule may flag a turn that was fine, and the detail says why it fired so a person can tell.

    unbacked_refusal  an outline edit ended "not applied" and no tool refused anything for that instruction (`instruction`, `reason`)
    raw_code          the reply the customer reads shows an internal ID as plain text (`code`); the turn's end takes these out
                      (`without_raw_codes`), so the flag fires only when one got past it
    user_repeats      the customer's message says the turn before did not do it, or repeats an earlier message
                      (`previous_turn_id` is the turn it points at, `why` the phrase or the earlier words)
    change_not_made   the plan listed changes, or a change tool ran and worked, and nothing was written: no entry of this turn in
                      the correction log and no new stored outline, table, calendar or chart (`ids`, `tools`)
    empty_reply       a model call that writes the reply gave no answer, or at most a few characters, and asked for no tool, and no later
                      call of the turn wrote the reply (`seqs`); a loop draft that the compose call replaced is not one
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import TYPE_CHECKING

from ..domain.records import Rec, flag, number, recs, text
from ..domain.types import Json
from ..outline.stored import stored_outlines
from ..store.layout import BidPaths
from ..summaries.table import stored_tables
from .calendars import stored_calendars
from .charts import stored_charts
from .guards import own_entries, unmade
from .tools import BY_NAME, PLANNING_TOOLS

if TYPE_CHECKING:
    from .state import TurnState

KINDS = {
    "unbacked_refusal": "an outline edit was not applied and no tool refused anything for it",
    "raw_code": "the reply shows an internal ID as plain text",
    "user_repeats": "the customer says the turn before failed, or repeats an earlier message",
    "change_not_made": "a change was planned or run and nothing was written",
    "empty_reply": "a model call that writes the reply gave nothing back",
}

# The customer's own words that say the turn before did not do what they asked. Short, English, and wrong now and then ("still" in
# "should it still be a part?"): the flag is a pointer to look at, not a finding. Matched on the message lower-cased, apostrophes plain.
REPEAT_PHRASES = (
    r"\bstill\b", r"\bagain\b",
    r"\bdidn't\b", r"\bdid not\b",
    r"\bnot (?:been )?(?:done|fixed|applied|changed|updated)\b",
    r"\bi meant\b", r"\bi(?: am|'m) (?:referring|talking)\b", r"\bnot what i (?:asked|meant|said)\b",
)
# A message that is nearly one the customer wrote before is a repeat: at least this share of the words of the two together are shared
# (Jaccard on the sets of words), and both have at least MIN_WORDS words, so "Yes, go ahead." said twice is not a repeat.
SAME_SHARE = 0.8
MIN_WORDS = 4
EMPTY_CHARS = 3  # a reply this short or shorter (a stray character) is empty
REPLY_CALLS = ("loop", "final", "compose")  # the purposes of the model calls that write the reply

_MARKER = re.compile(r"\[\[[^\[\]]*\]\]")  # [[source:...]], [[outline:...]], [[table:...]]: what the app turns into a link or a card
_PLAN = re.compile(r"^\s*Plan:\s*[\s\S]*?(?:\n\s*\n|$)", re.IGNORECASE)  # the plan's steps, which the app shows in its own folded tray
# An internal ID shown as plain text in single brackets: [q:f_...] (a conflict as the plan steps name it), [d:...] (a conflict), [o_...] (an
# outline), [k_...] (a calendar). Not a `[[outline:o_...]]` marker, which the app draws, and not [f_...], which it links (web/src/lib/factTokens.ts).
RAW_CODE = re.compile(r"(?<!\[)\[(?:q:f_[0-9a-f]+|d:[\w.-]+|o_[0-9a-f]+|k_[0-9a-f]+)\](?!\])")
_QUOTED_FACT = re.compile(r"(?<!\[)\[q:(f_[0-9a-f]+)\](?!\])")  # [q:f_...] names a fact the app can link: it becomes [f_...]
_SPACE_BEFORE_MARK = re.compile(r"[ \t]+(?=[.,;:!?])")
_RUN_OF_SPACES = re.compile(r"(?<=\S)[ \t]{2,}")
_REPEAT = re.compile("|".join(REPEAT_PHRASES))
_WORD = re.compile(r"[a-z0-9']+")
CHANGE_TOOLS = frozenset(n for n, t in BY_NAME.items() if t.changes and n not in PLANNING_TOOLS)  # the tools that change something


def shown(reply: str) -> str:
    """A reply as the user reads it: without its plan's steps (`web/src/lib/planView.ts` planMessage) and its markers (a table, an
    outline card, a source)."""
    return _MARKER.sub(" ", _PLAN.sub("", reply, count=1))


def without_raw_codes(reply: str) -> str:
    """The reply with its internal codes taken out (`RAW_CODE`): [q:f_x] becomes [f_x], which the app links; any other code is removed,
    and the line it was on loses the double space or the space before a full stop it left. A line with no code is not touched."""
    if not RAW_CODE.search(reply):
        return reply
    lines = []
    for line in reply.split("\n"):
        if RAW_CODE.search(line):
            line = RAW_CODE.sub("", _QUOTED_FACT.sub(r"[\1]", line))
            line = _RUN_OF_SPACES.sub(" ", _SPACE_BEFORE_MARK.sub("", line)).rstrip()
        lines.append(line)
    return "\n".join(lines)


def stored_ids(paths: BidPaths) -> set[str]:
    """The IDs of the outlines, tables, calendars and charts the bid has stored."""
    return stored_outlines(paths) | stored_tables(paths) | stored_calendars(paths) | stored_charts(paths)


def _plain(message: str) -> str:
    return message.lower().replace("’", "'")


def _words(message: str) -> set[str]:
    return set(_WORD.findall(_plain(message)))


def _fault(kind: str, detail: str, **ids: Json) -> Rec:
    return {"kind": kind, "detail": detail, **ids}


def _unbacked(edits: Sequence[Rec]) -> list[Rec]:
    """An edit that ended "not applied" with no refusal behind it: the reason came from the editing model alone."""
    return [_fault("unbacked_refusal", f"An outline edit was not applied and no tool refused it. The reason given: {text(e, 'why_not') or '(none)'}",
                   instruction=text(e, "instruction"), reason=text(e, "why_not"))
            for e in edits if e.get("unbacked") is True]


def _raw(reply: str) -> list[Rec]:
    code = RAW_CODE.search(shown(reply))
    return [_fault("raw_code", f"The reply shows the internal code {code.group()}", code=code.group())] if code else []


def _repeats(said: str, earlier: Sequence[tuple[str, str]]) -> list[Rec]:
    """The customer's words say the turn before failed (`REPEAT_PHRASES`, then the last earlier turn), or are nearly an earlier
    message of theirs (`SAME_SHARE`, that turn). `earlier`: (turn ID, text) of the customer's messages before this one, oldest first."""
    if not earlier:
        return []
    if found := _REPEAT.search(_plain(said)):
        return [_fault("user_repeats", f"The customer's message has \"{found.group()}\": the turn before may not have done it",
                       previous_turn_id=earlier[-1][0], why=found.group())]
    mine = _words(said)
    for turn, before in reversed(earlier):
        theirs = _words(before)
        if len(mine) >= MIN_WORDS and len(theirs) >= MIN_WORDS and len(mine & theirs) / len(mine | theirs) >= SAME_SHARE:
            return [_fault("user_repeats", f"The customer's message is nearly the same as an earlier one: \"{before[:80]}\"",
                           previous_turn_id=turn, why=before[:80])]
    return []


def _not_made(events: Sequence[Rec], listed: Sequence[str], wrote: bool) -> list[Rec]:
    """Changes planned and left unmade (the report's `not_made`, `guards.unmade`), or a change tool that worked while nothing was written."""
    ran = sorted({text(e, "name") for e in events if e.get("event") == "tool" and e.get("ok") is True and text(e, "name") in CHANGE_TOOLS})
    if listed:
        return [_fault("change_not_made", f"The plan listed {len(listed)} change{'s' if len(listed) != 1 else ''} that nothing made", ids=[*listed], tools=[*ran])]
    if ran and not wrote:
        return [_fault("change_not_made", f"{', '.join(ran)} ran and worked, and nothing was written", ids=[], tools=[*ran])]
    return []


def _reply_calls(events: Sequence[Rec]) -> list[tuple[int, int, bool, bool]]:
    """The model calls that write the reply and asked for no tool, in order: (seq, characters, a model answered, the stream was cut)."""
    return [(number(e, "seq"), number(e, "text_chars"), bool(text(e, "model")), flag(e, "cut"))
            for e in events if e.get("event") == "llm_call" and text(e, "purpose") in REPLY_CALLS and not recs(e, "tool_calls")]


def _replaced(seq: int, calls: Sequence[tuple[int, int, bool, bool]]) -> bool:
    """A later call of the turn wrote the reply: the customer got an answer, so a short or cut call before it is no fault."""
    return any(later > seq and chars > EMPTY_CHARS for later, chars, _, _ in calls)


def call_states(events: Sequence[Rec]) -> dict[int, str]:
    """The `seq` of each model call that no model answered, with what it was: "failed" (an error, or no answer and nothing to explain it),
    or "replaced" (a loop draft that was cut at its first words, or a few characters, and a later call wrote the reply). One rule, shared
    by the empty-reply flag and the Developer page; calls a model answered are not listed."""
    calls = _reply_calls(events)
    out: dict[int, str] = {}
    for e in events:
        if e.get("event") != "llm_call" or text(e, "model"):
            continue
        seq = number(e, "seq")
        short = (text(e, "purpose") in REPLY_CALLS and not recs(e, "tool_calls") and number(e, "text_chars") <= EMPTY_CHARS
                 and _replaced(seq, calls))
        out[seq] = "replaced" if not text(e, "error") and (flag(e, "cut") or short) else "failed"
    return out


def _empty(events: Sequence[Rec]) -> list[Rec]:
    """Model calls that write the reply and gave no answer (no `model`) or a few characters, with no tool asked for, when no later call of
    the turn wrote the reply. A loop draft cut short and replaced by the compose call is not a fault: the customer got an answer."""
    calls = _reply_calls(events)
    seqs = [seq for seq, chars, answered, cut in calls if chars <= EMPTY_CHARS and (not answered or chars == 0) and not cut and not _replaced(seq, calls)]
    if not seqs:
        return []
    return [_fault("empty_reply", f"{len(seqs)} reply-writing model call{'s' if len(seqs) != 1 else ''} gave nothing back, "
                   "and no later call wrote the reply", seqs=[*seqs])]


def faults_of(events: Sequence[Rec], *, reply: str, said: str, earlier: Sequence[tuple[str, str]] = (), edits: Sequence[Rec] | None = None,
              listed: Sequence[str] | None = None, wrote: bool | None = None) -> list[Rec]:
    """The faults of one turn, from its events and the reply. What the log does not hold is given: `edits` (what each outline edit
    said), `listed` (the planned changes no entry made) and `wrote` (anything written this turn); None for each of them skips that check,
    as for a turn read back from an old log."""
    found = [*_unbacked(edits or []), *_raw(reply), *_repeats(said, earlier)]
    if listed is not None or wrote is not None:
        found += _not_made(events, listed or [], True if wrote is None else wrote)
    return [*found, *_empty(events)]


def of_turn(s: TurnState, reply: str) -> list[Rec]:
    """The faults of the turn that has just finished, `reply` being the text stored for it."""
    ctx = s.ctx
    paths = ctx.ledger.bid.paths
    earlier = [(text(m, "turn_id"), text(m, "text")) for m in s.store.messages() if m.get("role") == "user" and text(m, "turn_id") not in ("", s.tlog.turn_id)]
    wrote = bool(own_entries(ctx)) or bool(stored_ids(paths) - ctx.stored_before)
    return faults_of(s.tlog.events, reply=reply, said=s.user_text, earlier=earlier, edits=ctx.outline_edits, listed=unmade(ctx), wrote=wrote)
