"""What the planning steps say to the model, and what the judge is asked. Wording measured with `fact-extractor eval chat`: change it only with
a measurement. The words are in `prompts/plan-*.md` and `prompts/feedback*.md`; the ones that take numbers or names are filled in by
`explore_prompt`, `propose_json_prompt` and the callers of the refusals. What the customer is shown and what is replayed as history stay here.
"""

from __future__ import annotations

from ..text.templates import fill, load, load_sections

MAX_STEPS = 10
MAX_STEP_IDS = 4  # fact IDs one step may name; the rest belong in the findings

_pkg = "fact_extractor.chat"

REVISE_PROMPT = load(_pkg, "prompts/plan-revise.md")

_PLAN_RULES = load(_pkg, "prompts/plan-rules.md", slots=("max_ids", "max_steps"))

CHANGES_RULE = " " + load(_pkg, "prompts/plan-changes.md")

EXPLORE_PROMPT = (
    load(_pkg, "prompts/plan-explore.md", slots=("read_tools", "rounds"))
    + "\n"
    + _PLAN_RULES
)


LAST_ROUND = load(_pkg, "prompts/plan-last-round.md")

PROPOSE_JSON_PROMPT = load(_pkg, "prompts/plan-json.md") + "\n" + _PLAN_RULES

EXPLORE_REFUSED = load(_pkg, "prompts/plan-refused.md")


NOT_IN_PLAN = load(_pkg, "prompts/plan-not-listed.md", slots=("id",))

NOT_IN_PLAN_FINAL = load(_pkg, "prompts/plan-not-listed-final.md", slots=("id",))

PROPOSED_ENOUGH = load(_pkg, "prompts/plan-proposed-enough.md")

NO_PLAN_RUNNING = load(_pkg, "prompts/plan-none-running.md")

NOT_MADE = load(_pkg, "prompts/plan-not-made.md", slots=("ids",))

NOT_MADE_NOTE = "\n\nNot changed, though the plan listed them: {ids}."

# A company-rule conflict is answered by a person's click only: said by the resolve_conflict refusal and by the plan refusal.
POLICY_CLICK = load(_pkg, "prompts/policy-conflict-click.md")
RESOLVE_POLICY_IN_PLAN = load(_pkg, "prompts/plan-resolve-policy.md", slots=("conflict_id", "click"))
SET_VALUE_IN_CONFLICT_POLICY = load(_pkg, "prompts/set-value-in-conflict-policy.md", slots=("key", "conflict_id", "title", "rule"))

IN_CONFLICT = load(_pkg, "prompts/plan-in-conflict.md", slots=("fact_id", "conflict_id", "title"))

IN_CONFLICT_POLICY = load(_pkg, "prompts/plan-in-conflict-policy.md", slots=("fact_id", "conflict_id", "title"))
IN_CONFLICT_PLANNING = load(_pkg, "prompts/plan-in-conflict-planning.md", slots=("fact_id", "conflict_id", "title"))

PLANNING_OVER = load(_pkg, "prompts/plan-over.md")

# The plan was one step, the answer, from what the lookups returned (DECISIONS 9.26): no tool runs after planning.
ANSWER_NOW = load(_pkg, "prompts/plan-answer-now.md")

EXECUTE_PROMPT = load(_pkg, "prompts/plan-execute.md", slots=("steps",))

# What the next message is handed of the facts planning read (DECISIONS 9.32): after a yes, and after a question to the customer.
READ_FACTS = load(_pkg, "prompts/plan-read.md", slots=("facts",))

ASKED_PROMPT = load(_pkg, "prompts/plan-asked.md", slots=("question", "facts"))

# What the customer is looking at (the outline and its numbered parts, and what the last turn changed): built by `onscreen.py` after the state message.
ON_SCREEN = load(_pkg, "prompts/plan-on-screen.md", slots=("outline_id", "parts", "last_turn"))

LAST_TURN = load(_pkg, "prompts/plan-last-turn.md", slots=("changes",))

# The bid has an outline the conversation has not shown (DECISIONS 9.56, stage 3b): built by `onscreen.py` in place of ON_SCREEN.
OUTLINE_UNSHOWN = load(_pkg, "prompts/plan-outline-unshown.md", slots=("outline_id", "parts"))

APPROVED_PROMPT = load(_pkg, "prompts/plan-approved.md")

ASK_APPROVAL = "Shall I go ahead? You can also tell me what to change."
ASSUMING = "I am assuming: {assumed}"
TAKING = "Taking this to mean: {assumed}"  # said in the reply when a plan that rests on a guess does not wait (a question that changes nothing)

CANCELLED = "All right, I will not do that. Nothing was changed."
NO_PLAN = "I could not write a plan for that. Could you say what you want done another way?"


_SETTING = load(_pkg, "prompts/feedback-setting.md") + "\n\n"

FEEDBACK_CHOICES: dict[str, str] = load_sections(
    _pkg, "prompts/feedback-choices.md", names=("approve", "revise", "cancel", "new_request"))

FEEDBACK_INSTRUCTIONS = _SETTING + load(_pkg, "prompts/feedback.md")


def explore_prompt(read_tools: list[str], rounds: int) -> str:
    text = fill(EXPLORE_PROMPT, read_tools=", ".join(read_tools), rounds=str(rounds), max_steps=str(MAX_STEPS),
                max_ids=str(MAX_STEP_IDS))
    return text + CHANGES_RULE


_JSON_SHAPE = '{"steps": ["..."], "findings": "..."}'
_JSON_SHAPE_LISTED = '{"steps": ["..."], "findings": "...", "changes": [{"op": "edit", "id": "..."}], "assumed": ""}'
if _JSON_SHAPE not in PROPOSE_JSON_PROMPT:
    raise ValueError("prompts/plan-json.md no longer holds the plain JSON shape that propose_json_prompt widens")


def propose_json_prompt() -> str:
    text = fill(PROPOSE_JSON_PROMPT, max_steps=str(MAX_STEPS), max_ids=str(MAX_STEP_IDS))
    return text.replace(_JSON_SHAPE, _JSON_SHAPE_LISTED) + CHANGES_RULE

# What the next message is handed when the customer clicked a button of ask_customer's card.
PICKED_PROMPT = load(_pkg, "prompts/plan-picked.md", slots=("option", "label"))

# What the next message is handed when the customer clicked a button of an open question of an outline.
OUTLINE_PICKED_PROMPT = load(_pkg, "prompts/plan-outline-picked.md", slots=("outline_id", "question", "finding", "option", "label"))

# What the next message is handed when the customer picked answers of a conflict that clash and wants to talk it through.
CONFLICT_PICKED_PROMPT = load(_pkg, "prompts/plan-conflict-picked.md", slots=("title", "conflict_id", "clashes", "picked", "words"))

# What the next message is handed when the customer talks about an open conflict (a suggested answer clicked, or their own words).
CONFLICT_TALK_PROMPT = load(_pkg, "prompts/plan-conflict-talk.md",
                            slots=("title", "conflict_id", "clicked", "question", "description", "sources", "options", "suggestions"))
