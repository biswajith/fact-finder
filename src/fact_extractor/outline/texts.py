"""The words the outline steps send to a model: one markdown file a step (`prompts/`), sent as the system message.

Each file is a step's instruction and its answer format joined. They started as the trial's wording and were changed by the
2026-12-07 redesign (DECISIONS 9.48; docs/outline-how-it-works.md). The purposes name the calls in the call log.
"""

from __future__ import annotations

from ..text.templates import load

_PKG = "fact_extractor.outline"

FIND = load(_PKG, "prompts/find-system.md")  # does the buyer prescribe the parts of the response
STRUCTURE = load(_PKG, "prompts/structure-system.md")  # the parts, in order
PLACE = load(_PKG, "prompts/place-system.md")  # where each item is answered
PLAN = load(_PKG, "prompts/plan-system.md") + "\n"  # what to write in one part (the trial's text ends in a newline: a file cannot)
REVIEW_ALL = load(_PKG, "prompts/review-all-system.md")  # two parts that are one; a part that is another's file
REVIEW_PART = load(_PKG, "prompts/review-part-system.md")  # an item missing a place, or in the wrong one
REPAIR = load(_PKG, "prompts/repair-system.md")  # settle the findings with the tools

EFFORT = "medium"  # accuracy first: the effort the write-ups and the rule check use
MAX_TOKENS = 32000  # thinking counts toward the cap: with the completion default the structure answer came back empty

P_FIND = "OUTLINE_FIND"
P_STRUCTURE = "OUTLINE_STRUCTURE"
P_PLACE = "OUTLINE_PLACE"
P_PLACE_AGAIN = "OUTLINE_PLACE_AGAIN"
P_PLAN = "OUTLINE_PLAN"
P_PLAN_AGAIN = "OUTLINE_PLAN_AGAIN"
P_REVIEW = "OUTLINE_REVIEW"
P_REPAIR = "OUTLINE_REPAIR"
P_ANSWER = "OUTLINE_ANSWER"
P_EDIT = "OUTLINE_EDIT"
