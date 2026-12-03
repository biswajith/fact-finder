"""Shared by the widget tests: a scripted model that plans and writes write-ups, proposes and corrects widgets."""

from __future__ import annotations

import json
import re

from ledger_kit import cite_all

from fact_extractor.llm import Scripted
from fact_extractor.summaries.define import DEFINE_SYSTEM, REFINE_SYSTEM
from fact_extractor.summaries.writeup import PLAN_SYSTEM, WRITE_SYSTEM

DEFINED = {"title": "Deadlines", "about": "Every deadline, with its date", "codes": ["D"], "words": ["due"]}
REFINED = {"codes": ["D"], "words": ["due"], "skip_levels": [], "without": ["questions"], "did": "Left out the questions deadline."}


def plan(user: str) -> str:
    """A write-up plan from the facts shown: one section, a claim for each of the first two facts, in their own words."""
    facts = re.findall(r"^\[(f_[0-9a-z_]+)\] \([A-Z]+\) (.+)$", user, re.M)
    claims = [{"statement": t, "fact_ids": [f]} for f, t in facts[:2]]
    return json.dumps({"title": "Summary", "sections": [{"heading": "What the documents say", "show": [], "takeaway": "", "claims": claims}]})


def write(user: str) -> str:
    p = json.loads(user)
    return json.dumps({"title": p["title"], "sections": [{"heading": s["heading"], "text": " ".join(s["claims"])} for s in p["sections"]]})


def widget_model(defined: dict | None = None, refined: dict | None = None, fail: str = "") -> Scripted:
    """The summaries model of the widget tests. `fail` names a prompt (plan, define, refine) whose call raises."""

    def answer(system: str, user: str) -> str:
        for name, prompt, reply in (("plan", PLAN_SYSTEM, lambda: plan(user)), ("write", WRITE_SYSTEM, lambda: write(user)),
                                    ("define", DEFINE_SYSTEM, lambda: json.dumps(defined or DEFINED)),
                                    ("refine", REFINE_SYSTEM, lambda: json.dumps(refined or REFINED))):
            if system == prompt:
                if fail == name:
                    raise RuntimeError(f"the {name} call failed")
                return reply()
        return cite_all(system, user)

    return Scripted(completions=answer)
