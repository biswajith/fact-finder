"""DEFINE and REFINE: the two model calls that let a reader make a widget in words.

DEFINE turns what the reader asks to see into a title, a task for the writer, a scope (categories, flags and words) and a
shape: a write-up, or a table with its columns. REFINE
turns a correction in words ("also include cyber insurance", "leave out our notes") into a new scope; it sees the facts the
widget picks now, so it keeps the words the wanted ones are written in. The reader never
edits a scope directly: they see the facts it selects (`widgets.preview`) and correct them.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Sequence

from ..domain.categories import CATEGORIES
from ..domain.records import Rec, is_example, items, text
from ..domain.types import Json
from ..llm import CompletionClient
from ..text.templates import load
from .widgets import FLAGS, MAX_TITLE, form_of, scope_of, select

DEFINE_SYSTEM = load("fact_extractor.summaries", "prompts/widget-define.md")
REFINE_SYSTEM = load("fact_extractor.summaries", "prompts/widget-refine.md")
MAX_SAID = 600
REFINE_SHOWN = 60  # facts REFINE sees of those the widget picks now: enough to see the words the wanted ones use


def json_object(raw: str) -> Rec:
    """The JSON object of an answer (a ```json fence is allowed); ValueError when there is none."""
    m = re.search(r"\{.*\}", raw, re.S)
    try:
        data: Json = json.loads(m.group(0)) if m else None
    except json.JSONDecodeError as e:
        raise ValueError("the model's answer is not JSON") from e
    if not isinstance(data, dict):
        raise ValueError("the model's answer is not a JSON object")
    return data


def _counted(facts: Sequence[Rec]) -> list[Rec]:
    """The facts a widget can draw on: not deleted, and not a worked example (it never feeds a widget, `widgets.select`)."""
    return [f for f in facts if not f.get("deleted") and not is_example(f)]


def categories_block(facts: Sequence[Rec]) -> str:
    """The categories the model may pick, with how many of the bid's facts each has (examples left out)."""
    counts = Counter(text(f, "category") for f in _counted(facts))
    return "\n".join(f"{code}: {name} ({counts.get(code, 0)} {'fact' if counts.get(code, 0) == 1 else 'facts'} on this bid)"
                     for code, name in CATEGORIES.items())


def flags_block(facts: Sequence[Rec]) -> str:
    """The flags the model may pick facts by, with what each means and how many of the bid's facts have it (examples left out)."""
    counts = Counter(x for f in _counted(facts) for x in items(f, "flags"))
    return "\n".join(f"{flag}: {meaning} ({counts.get(flag, 0)} {'fact' if counts.get(flag, 0) == 1 else 'facts'} on this bid)"
                     for flag, meaning in FLAGS.items())


def _said(value: str, what: str) -> str:
    out = value.strip()
    if not out or len(out) > MAX_SAID:
        raise ValueError(f"{what} must be 1 to {MAX_SAID} characters")
    return out


async def define(client: CompletionClient, description: str, facts: Sequence[Rec]) -> Rec:
    """A proposed definition from what the reader asked for: title, about, scope, shape and columns. Nothing is stored."""
    asked = _said(description, "the description")
    user = f"CATEGORIES\n{categories_block(facts)}\n\nFLAGS\n{flags_block(facts)}\n\nREQUEST\n{asked}"
    raw = json_object(await client.ask(DEFINE_SYSTEM, user, "WIDGET_DEFINE"))
    title = (text(raw, "title").strip() or asked)[:MAX_TITLE]
    return {"title": title, "about": text(raw, "about").strip() or asked, "scope": scope_of(raw),
            **form_of(raw, {"shape": "writeup"})}


async def refine(client: CompletionClient, *, about: str, scope: Rec, said: str, facts: Sequence[Rec], form: Rec | None = None) -> Rec:
    """The scope, shape and columns after the reader's correction, and one sentence saying what changed."""
    correction = _said(said, "the correction")
    now, was = scope_of(scope), form_of(form or {}, {"shape": "writeup"})
    current = json.dumps({**{k: now[k] for k in ("codes", "flags", "words", "skip_levels", "without")}, **was})
    picked = select({**now, "fact_ids": []}, facts)  # by its words, as the new scope will pick them
    shown = "\n".join(f"- {text(f, 'text')}" for f in picked[:REFINE_SHOWN]) or "(none)"
    user = (f"CATEGORIES\n{categories_block(facts)}\n\nFLAGS\n{flags_block(facts)}\n\nTHE WIDGET SHOWS\n{about.strip()}\n\nITS FACTS ARE PICKED BY\n{current}"
            f"\n\nTHE FACTS IT PICKS NOW ({min(len(picked), REFINE_SHOWN)} of {len(picked)})\n{shown}\n\nTHE READER SAYS\n{correction}")
    raw = json_object(await client.ask(REFINE_SYSTEM, user, "WIDGET_REFINE"))
    return {"scope": {**scope_of(raw), "fact_ids": []}, **form_of(raw, was),
            "did": text(raw, "did").strip() or "Changed which facts it uses."}
