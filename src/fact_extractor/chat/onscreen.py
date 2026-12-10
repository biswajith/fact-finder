"""What the customer is looking at, told to the model by code (docs/chat-fix-plan.md 8.2, DECISIONS 9.56): the outline the
conversation has shown, its parts numbered as the card and the page number them, and what the last turn changed. No model is called.

The outline is the one the latest stored reply that shows one names (its `[[outline:ID]]` marker); when a later outline replaced it, the
bid's latest is shown instead. Nothing is said of a last turn that changed nothing; one that changed something is told to the model with or without an outline note. A conversation that never showed an outline, when the bid has one, gets a second
note instead (stage 3b): the outline and its parts, "not shown in this conversation yet", so a part named by number or title is checked
against it before the buyer's facts are touched. No outline in the bid, no note.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from ..domain.records import Rec, as_list, recs, strs, sub, text
from ..domain.types import Json
from ..outline.stored import latest_outline, stored_outline
from ..store.layout import BidPaths
from ..text.templates import fill
from .planprompts import LAST_TURN, ON_SCREEN, OUTLINE_UNSHOWN

_MARKER = re.compile(r"\[\[outline:(o_[0-9a-f]{10})\]\]")
MAX_CHANGES = 6  # changes of the last turn the note lists
MAX_LINE = 160  # characters of one change


def _named(stored: Sequence[Rec]) -> str | None:
    """The outline the latest stored reply that shows one names, or None when no reply showed an outline."""
    return next((m.group(1) for r in reversed(stored) if r.get("role") == "assistant" and (m := _MARKER.search(text(r, "text")))), None)


def shown_outline(paths: BidPaths, stored: Sequence[Rec]) -> Rec | None:
    """The outline on screen: the one the latest reply that shows an outline names, or the bid's latest when that one was replaced or
    is gone; None when no reply showed one, or the bid has none."""
    named = _named(stored)
    if named is None:
        return None
    latest = latest_outline(paths)
    found = stored_outline(paths, named)
    return found if found is not None and latest is not None and text(latest, "id") == named else latest


def numbered_parts(outline: Rec) -> str:
    """The parts as "N. title" in record order, the numbers the card and the page show."""
    return "\n".join(f"{n}. {text(p, 'title')}" for n, p in enumerate(recs(outline, "parts"), start=1))


def _clip(line: str) -> str:
    line = " ".join(line.split())
    return line if len(line) <= MAX_LINE else line[: MAX_LINE - 1].rstrip() + "…"


def changed_by(reply: Rec) -> list[str]:
    """What a stored reply changed, one line each: the rows of its report (the facts and rows the Changes page words) and the outline
    edits it made (`outline_edits`, what each said it did)."""
    rows = recs(sub(reply, "report"), "changed")
    lines = [text(r, "description") or f"{text(r, 'op')}: {text(r, 'fact_text')}" for r in rows]
    lines += [d for e in recs(reply, "outline_edits") for d in strs(e, "did")]
    return [_clip(x) for x in lines if x.strip()][:MAX_CHANGES]


def outline_edits_of(edits: Sequence[Rec]) -> list[Json]:
    """What a reply keeps of the outline edits of its turn: the customer's words and what each did, for those that changed the outline."""
    return as_list({"words": text(e, "words")[:MAX_LINE], "did": as_list(strs(e, "did"))} for e in edits if e.get("changed") is True)


def on_screen(paths: BidPaths, stored: Sequence[Rec]) -> str:
    """The note for the model: the outline on screen (with what the last turn changed); or, when the conversation has shown none and the
    bid has one, that outline named as not shown yet; and, whenever the last turn changed something, the last-turn block, alone when
    there is no outline note; "" when nothing of these. `stored`: the session's messages so far."""
    last = next((m for m in reversed(stored) if m.get("role") == "assistant"), None)
    changes = changed_by(last) if last is not None else []
    block = fill(LAST_TURN, changes="; ".join(changes)) if changes else ""
    outline = shown_outline(paths, stored)
    if outline is not None:
        return fill(ON_SCREEN, outline_id=text(outline, "id"), parts=numbered_parts(outline), last_turn=block).rstrip()
    latest = latest_outline(paths) if _named(stored) is None else None
    unshown = fill(OUTLINE_UNSHOWN, outline_id=text(latest, "id"), parts=numbered_parts(latest)) if latest is not None else ""
    return "\n".join(x for x in (unshown, block) if x)
