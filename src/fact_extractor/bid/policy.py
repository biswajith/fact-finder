"""POLICY: the buyer's terms and our own plans against the company's rules (docs/company-rules-plan.md, step 2).

The company's rules (`company/rules.py`: the ones switched on) are shown with the bid's current statements: the buyer's
terms (facts of levels 1 and 2 whose category, or `also`, is C, G, X, R or S) and our plans (levels 3 and 4, any
category). The call names, per statement, the rules it breaks; the answer is closed (statement and rule numbers). Every call
holds all the rules; the statements go in batches of at most `BATCH`, since a bid can hold hundreds of buyer terms.

The answer is stored (`answers/policy.json`) with the rules it was given for (id and words), the statements, and the
`prompt` wording, and asked for again when any of them changes. A batch that failed keeps what the stored answer said about
its statements and leaves the stored rules, statements and wording as they were, so the next run asks again. With no client
nothing is asked and the stored answer stays; with no rule on or no statement there is nothing to ask. This module does
not make conflicts of the answer.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from ..company.rules import Rule
from ..domain.ids import prompt_hash
from ..domain.records import Rec, is_example, is_q, is_replaced, number, rec_list, text
from ..domain.types import Json
from ..extract import CallSpec, Config, Executor
from ..llm import LLMClient
from ..text.templates import load
from .breaches import _source

BATCH = 150  # statements in one call
POLICY_MAX_OUTPUT_TOKENS = 3000
POLICY_EFFORT = "medium"  # a missed breach means an unapproved exception; the calls are few per bid
BUYER_CODES = frozenset("CGXRS")

POLICY_SYSTEM = load("fact_extractor.bid", "prompts/policy-system.md")

_LINE = re.compile(r"^\s*S(\d+)\s*\|\s*(C\d+(?:\s*,\s*C\d+)*)\s*$", re.M)


def _current(f: Rec) -> bool:
    return not is_q(f) and not is_replaced(f) and not is_example(f)


def statements(facts: Sequence[Rec]) -> list[Rec]:
    """The current facts the call judges, in bid order: the buyer's terms and our plans."""
    return [f for f in facts if _current(f) and (
        (1 <= number(f, "level") <= 2 and (text(f, "category") in BUYER_CODES or text(f, "also") in BUYER_CODES))
        or number(f, "level") in (3, 4))]


def _side(f: Rec) -> str:
    return "buyer" if number(f, "level") <= 2 else "ours"


def _flat(s: str) -> str:
    return " ".join(s.replace("|", "/").split())


def rules_on(rules: Sequence[Rule]) -> list[Rule]:
    return [r for r in rules if r.on]


def policy_task(rules: Sequence[Rule], facts: Sequence[Rec]) -> str:
    rule_lines = "\n".join(f"C{n}|{_flat(r.name)}|{_flat(r.words)}" for n, r in enumerate(rules, start=1))
    fact_lines = "\n".join(f"S{n}|{_side(f)}|{_source(f)}|{_flat(text(f, 'text'))}" for n, f in enumerate(facts, start=1))
    return f"TASK POLICY\n\nRULES:\n{rule_lines}\n\nSTATEMENTS:\n{fact_lines}"


def policy_prompt() -> str:
    """Which wording POLICY is asked with: the system prompt and the task for one stand-in rule and one statement of each side."""
    rule = Rule("r0", "A rule", "A rule.", "", True, True, "")
    buyer: Rec = {"doc_no": 1, "level": 1, "text": "A buyer term.", "citations": []}
    ours: Rec = {"doc_no": 2, "level": 3, "text": "A plan.", "citations": []}
    return prompt_hash(POLICY_SYSTEM, policy_task([rule], [buyer, ours]))


def parse_breaks(answer: str, statement_count: int, rule_count: int) -> list[tuple[int, list[int]]]:
    """(statement number, rule numbers) per answer line, 1-based; numbers out of range are dropped, as is a statement named twice."""
    out: dict[int, list[int]] = {}
    for m in _LINE.finditer(answer):
        s = int(m.group(1))
        if not 1 <= s <= statement_count or s in out:
            continue
        kept = list(dict.fromkeys(r for r in (int(c.strip()[1:]) for c in m.group(2).split(",")) if 1 <= r <= rule_count))
        if kept:
            out[s] = kept
    return sorted(out.items())


def _rule_keys(rules: Sequence[Rule]) -> list[Json]:
    return [{"id": r.id, "words": r.words} for r in rules_on(rules)]


def _ids(fs: Sequence[Rec]) -> list[Json]:
    return [*sorted(text(f, "fact_id") for f in fs)]


def is_stale(stored: Mapping[str, Json] | None, current_rules: Sequence[Rule]) -> bool:
    """Whether the rules on now differ (an id, or the words) from the ones the stored answer was given for."""
    return (stored or {}).get("rules", []) != _rule_keys(current_rules)


def _empty(rules: Sequence[Json], stmts: Sequence[Json], calls: list[Json]) -> Rec:
    return {"rules": [*rules], "statements": [*stmts], "breaks": [], "asked": False, "calls": calls}


def _nothing_to_ask(old: Rec, *, keys: list[Json], ids: list[Json], askable: bool) -> Rec | None:
    """The answer when nothing needs asking: the stored one is current, or there is nothing to judge."""
    if old.get("rules") == keys and old.get("statements") == ids and old.get("prompt") == policy_prompt():
        return {**old, "asked": False}
    if not askable:
        return _empty(keys, ids, [])
    return None


async def check_policy(facts: Sequence[Rec], rules: Sequence[Rule], client: LLMClient | None, *,
                       stored: Mapping[str, Json] | None = None, cfg: Config | None = None) -> Rec:
    """What `policy.json` holds: `{"rules": [{"id", "words"}], "statements": [ids], "breaks": [{"fact", "rules": [rule ids]}],
    "asked", "calls", "prompt"}`. Not asked again when the rules on, the statements and the wording are those the stored
    answer was given for; with no rule on or no statement there is nothing to ask; a failed batch keeps the stored answer
    for its statements (and the rest as stored, so the next run asks again); no client asks nothing."""
    on, stmts = rules_on(rules), statements(facts)
    keys, ids = _rule_keys(on), _ids(stmts)
    old: Rec = {**stored} if stored else {}
    if (nothing := _nothing_to_ask(old, keys=keys, ids=ids, askable=bool(on and stmts))) is not None:
        return nothing
    if client is None:
        return {**old, "asked": False} if old else _empty([], [], [])
    run = Executor(client, cfg or Config(), system="", document="")
    batches = [stmts[i:i + BATCH] for i in range(0, len(stmts), BATCH)]
    done = await run.run_round([CallSpec(f"POLICY#{n}", "policy", policy_task(on, b), POLICY_MAX_OUTPUT_TOKENS, effort=POLICY_EFFORT,
                                         system=POLICY_SYSTEM) for n, b in enumerate(batches, start=1)])
    calls: list[Json] = [c.to_json() for c in run.records]
    kept = {text(b, "fact"): b for b in rec_list(old.get("breaks"))}
    breaks: list[Json] = []
    for batch, got in zip(batches, done, strict=True):
        breaks += _batch_breaks(batch, got.text, on) if got.record.status != "failed" else [kept[i] for i in _ids_of(batch) if i in kept]
    asked = any(g.record.status != "failed" for g in done)
    if len(done) == sum(g.record.status != "failed" for g in done):
        return {"rules": keys, "statements": ids, "breaks": breaks, "asked": True, "calls": calls, "prompt": policy_prompt()}
    # a batch failed: the stored rules, statements and wording stay, so the next run asks again
    return {**(old or _empty([], [], [])), "breaks": breaks, "asked": asked, "calls": calls}


def _ids_of(fs: Sequence[Rec]) -> list[str]:
    return [text(f, "fact_id") for f in fs]


def _batch_breaks(batch: Sequence[Rec], answer: str, on: Sequence[Rule]) -> list[Json]:
    return [{"fact": text(batch[s - 1], "fact_id"), "rules": [on[c - 1].id for c in cs]} for s, cs in parse_breaks(answer, len(batch), len(on))]


__all__ = ["POLICY_SYSTEM", "check_policy", "is_stale", "parse_breaks", "policy_prompt", "policy_task", "statements"]
