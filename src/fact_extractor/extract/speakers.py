"""Who speaks each line of a call, and which side is each person on: the buyer's, ours, or another party's (an
advisor, a partner)?

A call comes in any layout (a PDF, a Word file, a chat export, JSON from a call system), so code does not look for
speaker labels. `find_voices` asks the model, in batches of numbered lines, who speaks each line, and keeps a name
only if the document writes it. `by_model` then asks which side each person is on; the rules in `bid.propose_speakers`
add the team list and the buyer's facts. The user confirms every side before the call is read.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping, Sequence
from typing import Protocol

from ..domain.ids import prompt_hash
from ..domain.types import Json
from ..domain.units import Tagged
from ..llm import LLMClient, Request
from ..text import first_words
from .calls import ask
from .classify import first_text

SIDES = ("buyer", "ours", "other", "unknown")
OPENING_WORDS = 1500  # how much of the call the model reads
WHO_BATCH = 80  # lines per WHO call
WHO_CONTEXT = 6  # lines before a batch shown for who was speaking
WHO_OPENING = 300  # words of the document's start shown with every batch
_REASON_MAX = 120
_ATTENDEE_FIELDS = ("id", "name", "organisation", "title", "note", "email")

WHO_SYSTEM = """You are given numbered lines of a document that records people speaking: a call, a meeting or an interview, saved in whatever layout the tool that made it uses. For each numbered line, say who speaks the words on it.

- Write the person's name as the document writes it, in the fullest form the document gives, and the same form every time.
- A line that carries on what someone was saying is theirs, also after a page break.
- A line that no one speaks (a title, a date, an attendee list, a time stamp alone, a page header or footer) gets -.
- When the document does not show who speaks a line, write -. Do not guess from what is said.

Answer with one line per numbered line and nothing else, in this format:
ID|name or -
Then a last line: END|n, where n is the number of lines above."""

SYSTEM = """You are given the people on a call about a bid. For each one, say which side they are on:
- BUYER: works for the organisation that issued the RFP and will buy.
- OURS: works for the bidder whose team is preparing this bid.
- OTHER: works for any other organisation: an advisor to either side, a partner, a subcontractor, a competitor.
- UNKNOWN: nothing shows it.

Use the attendee list's organisations and notes first, then the team list, then what people say in the opening of the call. People from the same organisation are on the same side. An adviser hired by the buyer is OTHER, not BUYER, and the reason says whom they act for. Do not guess from a name alone.

Answer with one line per person and nothing else, in this format:
ID|SIDE|organisation|acts for (BUYER, OURS or -)|reason in under 15 words
Then a last line: END|n, where n is the number of lines above. Write the organisation as the attendee list or the call gives it, or - when none is shown."""


SPEAKERS_TASK = "TASK SPEAKERS\nSay which side each person is on.\nFormat: ID|SIDE|organisation|acts for (BUYER, OURS or -)|reason"


def who_task(first: str, last: str) -> str:
    return f"TASK WHO\nSay who speaks each line from {first} to {last}.\nFormat: ID|name or -"


def who_prompt() -> str:
    """Which wording WHO is asked with: the system prompt and the task for stand-in lines."""
    return prompt_hash(WHO_SYSTEM, who_task("p1.1", "p1.2"))


def speakers_prompt() -> str:
    """Which wording SPEAKERS is asked with."""
    return prompt_hash(SYSTEM, SPEAKERS_TASK)


class Spoken(Protocol):
    @property
    def text(self) -> str: ...
    @property
    def speaker(self) -> str: ...


def opening_text(units: Sequence[Spoken], words: int = OPENING_WORDS) -> str:
    """The start of a call as `Speaker name: sentence` lines (a line no one speaks as it is), up to `words` words."""
    return first_words([u.text for u in units], words, labels=[f"{u.speaker}: " if u.speaker else "" for u in units])


# --- which side is each person on -----------------------------------------------------------


def _cell(value: Json) -> str:
    return " ".join(str(value or "").replace("|", "/").split()) or "-"


def _rows(value: Json) -> list[dict[str, Json]]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def _list_of_text(value: Json) -> list[str]:
    return [str(v) for v in value] if isinstance(value, list) else []


def _message(speakers: Sequence[Mapping[str, Json]], opening: str, context: Mapping[str, Json]) -> tuple[str, str]:
    """The user message and the attendee list text it holds."""
    attendees = "\n".join(" | ".join(_cell(s.get(k, "")) for k in _ATTENDEE_FIELDS) for s in speakers)
    team = ", ".join(_list_of_text(context.get("team"))) or "-"
    others = ", ".join(_list_of_text(context.get("other_documents"))) or "-"
    text = (
        f"Bid: {context.get('bid_name') or '-'}\n"
        f"Our team: {team}\n"
        f"Phrases from the buyer's own documents:\n" + "\n".join(f"- {t}" for t in _list_of_text(context.get("buyer_names"))) + "\n"
        f"Other documents of the bid: {others}\n\n"
        f"ATTENDEES (ID | name | organisation | title | note | email)\n{attendees}\n\n"
        f"OPENING OF THE CALL\n{opening}"
    )
    return text, attendees


def _side_line(line: str, speakers: Mapping[str, Mapping[str, Json]], haystack: str) -> tuple[str, dict[str, str]] | None:
    """One answer line as (speaker id, side, organisation, acts for, reason); None when code does not keep it."""
    parts = [p.strip() for p in line.split("|", 4)]
    if len(parts) < 5 or parts[0] not in speakers:
        return None
    side = parts[1].lower()
    if side not in SIDES:
        return None
    given = "" if parts[2] in ("", "-") else parts[2]
    known = speakers[parts[0]].get("organisation")
    organisation = given if given and given.casefold() in haystack else (str(known) if known else "")
    acts_for = parts[3].lower() if parts[3].lower() in ("buyer", "ours") else ""
    return parts[0], {"side": side, "organisation": organisation, "acts_for": acts_for, "reason": parts[4][:_REASON_MAX]}


def parse_sides(answer: str, speakers: Mapping[str, Mapping[str, Json]], haystack: str) -> dict[str, dict[str, str]]:
    """The answer lines of the speaker call that code keeps, by speaker ID."""
    out: dict[str, dict[str, str]] = {}
    for line in answer.splitlines():
        kept = _side_line(line, speakers, haystack)
        if kept:
            out[kept[0]] = kept[1]
    return out


async def by_model(info: Mapping[str, Json], opening: str, context: Mapping[str, Json], *,
                   client: LLMClient) -> dict[str, dict[str, str]] | None:
    """The speaker call. `info` is `Bid.call_info`, `opening` the first words of the call. Code keeps a
    line only if its ID is a speaker given and its side is one of the four; an organisation only if it
    appears in the attendee list or the opening (else the one already known stands). Returns
    `{speaker id: {"side", "organisation", "acts_for", "reason"}}`, or None when the call fails."""
    rows = _rows(info.get("speakers"))
    speakers = {str(s["id"]): s for s in rows if s.get("id")}
    if not speakers:
        return {}
    document, attendees = _message(rows, opening, context)
    request = Request(SYSTEM, document, SPEAKERS_TASK, effort="low", max_output_tokens=min(2000, 150 + 90 * len(speakers)))
    text = await ask(client, request)
    if text is None:
        return None
    return parse_sides(text, speakers, f"{attendees}\n{opening}".casefold())


# --- who speaks each line -------------------------------------------------------------------


def _who_message(lines: Sequence[tuple[str, str]], span: range, opening: str) -> str:
    before = "\n".join(f"[{i}] {t}" for i, t in lines[max(0, span.start - WHO_CONTEXT):span.start])
    these = "\n".join(f"[{i}] {t}" for i, t in lines[span.start:span.stop])
    return (f"THE START OF THE DOCUMENT\n{opening}\n\n"
            + (f"THE LINES JUST BEFORE (do not answer for these)\n{before}\n\n" if before else "")
            + f"LINES\n{these}")


def _who_names(text: str, ids: set[str], haystack: str) -> dict[str, str]:
    """The lines of a WHO answer code keeps: an ID it asked about, and a name the document writes (any case)."""
    got: dict[str, str] = {}
    for line in text.splitlines():
        parts = [p.strip() for p in line.strip().strip("[]").split("|", 1)]
        if len(parts) < 2 or parts[0].strip("[]") not in ids:
            continue
        name = " ".join(parts[1].split())
        if name and name != "-" and name.casefold() in haystack:
            got[parts[0].strip("[]")] = name
    return got


async def _who_batch(client: LLMClient, lines: Sequence[tuple[str, str]], start: int, *, opening: str,
                     haystack: str) -> dict[str, str] | None:
    end = min(start + WHO_BATCH, len(lines))
    task = who_task(lines[start][0], lines[end - 1][0])
    request = Request(WHO_SYSTEM, _who_message(lines, range(start, end), opening), task, effort="low",
                      max_output_tokens=200 + 25 * (end - start))
    text = await ask(client, request)
    if text is None:
        return None
    return _who_names(text, {i for i, _t in lines[start:end]}, haystack)


async def find_voices(doc: Tagged, client: LLMClient) -> dict[str, str] | None:
    """Who speaks each unit of `doc`: `{unit ID: name}` for the units someone speaks, in document order. Code
    keeps an answer only for an ID it asked about and a name the document writes (any case). None when a call
    fails twice."""
    lines = [(a.id, " ".join(a.text.split())) for a in doc.anchors.values()]
    if not lines:
        return {}
    opening = first_text(list(doc.anchors.values()), WHO_OPENING)
    haystack = " ".join(t for _i, t in lines).casefold()
    answers = await asyncio.gather(*(_who_batch(client, lines, k, opening=opening, haystack=haystack) for k in range(0, len(lines), WHO_BATCH)))
    if any(a is None for a in answers):
        return None
    found: dict[str, str] = {}
    for a in answers:
        found.update(a or {})
    return {i: found[i] for i, _t in lines if i in found}
