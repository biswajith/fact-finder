"""The chat's prompts: the system prompt (rules 1-24 and 2a, categories, flags, how to write the answer), the state message that goes
before each customer message, and the one-line reminder of the answer form.

The system prompt is static: nothing in it changes when facts, conflicts or summaries change, so the API caches it. What does
change is in the state message, sent after the history. The answer form is said again next to each customer message because the
chat model runs without reasoning and ignored a rule that sat only in the long prompt (an outline came back as one paragraph,
2026-11-23).
"""

from __future__ import annotations

import re
from collections import Counter

from ..domain.categories import CATEGORIES, FLAGS
from ..domain.records import text
from ..ledger import State
from ..text.templates import fill, load, load_sections
from .skills import skill_list

_pkg = "fact_extractor.chat"

# The words are in prompts/*.md; the slots of the system prompt are the category and flag lists and the skills' list (`system_prompt`).
SYSTEM_PROMPT = load(_pkg, "prompts/system.md", slots=("categories", "flags", "skills"))

# Said again next to the customer's message (see the module docstring).
ANSWER_FORM = load(_pkg, "prompts/answer-form.md")

COMPOSE_INSTRUCTION = load(_pkg, "prompts/compose.md") + " " + ANSWER_FORM

# Said after COMPOSE_INSTRUCTION for a turn whose plan has a kind that shapes the reply (`compose_note`; DECISIONS 9.56).
_SHAPES = load_sections(_pkg, "prompts/compose-shape.md", names=("CHANGE", "CHECK"))
COMPOSE_SHAPE_CHANGE = _SHAPES["CHANGE"]
COMPOSE_SHAPE_CHECK = _SHAPES["CHECK"]


def compose_note(kind: str | None) -> str:
    """The note on the shape of the reply for a plan of this kind: do and correction, or check. Nothing for question, file or no kind."""
    return {"do": COMPOSE_SHAPE_CHANGE, "correction": COMPOSE_SHAPE_CHANGE, "check": COMPOSE_SHAPE_CHECK}.get(kind or "", "")


WRAP_UP = load(_pkg, "prompts/wrap-up.md")

# Added to the system prompt of a headless turn that writes an Overview card (`headless.py`).
CARD_TURN = load(_pkg, "prompts/card-turn.md")

# The system prompt of the headless turn that applies a customer's answer to a conflict (`conflict_spec.py`, DECISIONS 9.54).
CONFLICT_DECISION = load(_pkg, "prompts/conflict-decision.md")


# The same without rule 24: a headless turn (an Overview card) is not offered `use_skill`, so its prompt is the one it had before skills.
def _without_skills(prompt: str) -> str:
    """The system prompt as it was before skills: no rule 24 and no list (headless turns, which are not offered use_skill)."""
    out = re.sub(r"(?m)^24\. .*\n\{skills\}\n", "", prompt)
    assert out != prompt, "rule 24 and its {skills} slot were not found"
    return out


def system_prompt(*, skills: bool = True) -> str:
    """Static: nothing here changes when facts, conflicts or summaries change (the skills' list only when a skill file does), so the API can cache it."""
    lists = {"categories": "; ".join(f"{c} = {n}" for c, n in CATEGORIES.items()), "flags": ", ".join(FLAGS)}
    return fill(SYSTEM_PROMPT, **lists, skills=skill_list()) if skills else fill(_without_skills(SYSTEM_PROMPT), **lists)


def state_message(state: State) -> str:
    """The volatile part of the context, sent after the history and just before the new customer message."""
    count = Counter(text(f, "category") for f in state.visible())
    counts = ", ".join(f"{count.get(c, 0)} {name}" for c, name in CATEGORIES.items())
    needing = sum(v["status"] == "needs_review" for v in state.values)
    return (f"Current state: {len(state.visible())} facts ({counts}). "
            f"Open conflicts waiting for the customer: {sum(1 for c in state.conflicts if c['status'] == 'open')}. "
            + (f"Keyed values: {len(state.values)}, of which {needing} need a person. " if state.values else "")
            + ANSWER_FORM)
