"""POLICY: the buyer's terms and our own plans against the company's rules (docs/company-rules-plan.md, step 2).

The company's rules (`company/rules.py`: the ones switched on) are shown with the bid's current statements: the buyer's
terms (facts of levels 1 and 2 whose category, or `also`, is C, G, X, R or S) and our plans (levels 3 and 4, any
category). The call names, per statement, the rules it breaks; the answer is closed (statement and rule numbers). Every call
holds all the rules; the statements go in batches of at most `BATCH`, since a bid can hold hundreds of buyer terms. After the batches
(and the merge of the same rule and the same words) one more call (JOIN) is shown the exceptions of every rule that has two or more
and names those that are one commitment (a term repeated in other words, the items of one list); the code joins only the same rule and side.

A line of the answer is one commitment and one rule it breaks: the statements that state it, the rule, what the statements
ask of us and what we could offer within the rule. The answer is stored (`answers/policy.json`) with the rules it was given
for (id and words), the statements, and the `prompt` wording, and asked for again when any of them changes. A batch that failed keeps what the stored answer said about
its statements and leaves the stored rules, statements and wording as they were, so the next run asks again. With no client
nothing is asked and the stored answer stays; with no rule on or no statement there is nothing to ask. This module does
not make conflicts of the answer (`conflicts` does, for the build).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from ..company.rules import Rule
from ..domain.ids import conflict_id, prompt_hash
from ..domain import words
from ..domain.facts import Conflict, ConflictOption
from ..domain.records import Rec, as_list, is_example, is_q, is_replaced, number, rec_list, strs, text
from ..domain.types import Json
from ..extract import CallSpec, Config, Executor
from ..llm import LLMClient
from ..text.clip import clip
from ..text.templates import load
from .breaches import _source
from .conflicts import ASK_LABEL, document_conflict, option

BATCH = 150  # statements in one call: small enough that no break is missed; the JOIN call after the batches joins repeats
POLICY_MAX_OUTPUT_TOKENS = 5000
JOIN_MAX_OUTPUT_TOKENS = 1500
POLICY_EFFORT = "medium"  # a missed breach means an unapproved exception; the calls are few per bid
BUYER_CODES = frozenset("CGXRS")

POLICY_SYSTEM = load("fact_extractor.bid", "prompts/policy-system.md")
JOIN_SYSTEM = load("fact_extractor.bid", "prompts/policy-join-system.md")

_LINE = re.compile(r"^\s*(S\d+(?:\s*,\s*S\d+)*)\s*\|\s*C(\d+)\s*\|([^|\n]*)\|([^|\n]*)$", re.M)
_GROUP = re.compile(r"^\s*(E\d+(?:\s*,\s*E\d+)+)\s*$", re.M)
WORDS = 80  # the longest `asks` or `within` kept; the prompt asks for 8 words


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
    return prompt_hash(POLICY_SYSTEM, policy_task([rule], [buyer, ours]), JOIN_SYSTEM)


@dataclass(frozen=True)
class Line:
    """One line of the answer: the statements (1-based, ascending), the rule, what they ask of us, what we could offer within the rule
    (empty: the rule sets no limit and only reserves the commitment for someone's approval, a sign-off break)."""
    statements: tuple[int, ...]
    rule: int
    asks: str
    within: str


def _words(s: str) -> str:
    return clip(s, WORDS)


def parse_breaks(answer: str, statement_count: int, rule_count: int) -> list[Line]:
    """The lines of an answer. Numbers out of range are dropped, and a line left with no statement or no rule, or with `asks` or
    `within` empty (a `within` of "-" is a sign-off break and kept, with `within` empty), with it. A statement can be in several lines only for different rules: for the same rule the first line keeps it."""
    seen: set[tuple[int, int]] = set()
    out: list[Line] = []
    for m in _LINE.finditer(answer):
        rule, asks, within = int(m.group(2)), _words(m.group(3)), _words(m.group(4))
        signoff = m.group(4).strip() == "-"
        numbers = sorted({int(n.strip()[1:]) for n in m.group(1).split(",")})
        kept = tuple(n for n in numbers if 1 <= n <= statement_count and (n, rule) not in seen)
        if kept and 1 <= rule <= rule_count and asks and (within or signoff):
            seen.update((n, rule) for n in kept)
            out.append(Line(kept, rule, asks, "" if signoff else within))
    return out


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
    """What `policy.json` holds: `{"rules": [{"id", "words"}], "statements": [ids], "breaks": [{"facts": [fact ids], "rule": rule id,
    "asks", "within"}], "asked", "calls", "prompt"}`: one break for each commitment and rule it breaks. Not asked again when the rules on, the statements and the wording are those the stored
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
    stored_breaks = entries(old)
    breaks: list[Rec] = []
    for batch, got in zip(batches, done, strict=True):
        breaks = _joined(breaks, _batch_breaks(batch, got.text, on) if got.record.status != "failed" else _kept(stored_breaks, _ids_of(batch)))
    merged = as_list(await _join_same(breaks, stmts, on, run=run))
    calls: list[Json] = [c.to_json() for c in run.records]
    asked = any(g.record.status != "failed" for g in done)
    if len(done) == sum(g.record.status != "failed" for g in done):
        return {"rules": keys, "statements": ids, "breaks": merged, "asked": True, "calls": calls, "prompt": policy_prompt()}
    # a batch failed: the stored rules, statements and wording stay, so the next run asks again
    return {**(old or _empty([], [], [])), "breaks": merged, "asked": asked, "calls": calls}


def _ids_of(fs: Sequence[Rec]) -> list[str]:
    return [text(f, "fact_id") for f in fs]


def entries(stored: Mapping[str, Json]) -> list[Rec]:
    """The breaks of a stored answer as `{"facts", "rule", "asks", "within"}`; `within` is empty for a sign-off
    break. An answer stored before commitments (`{"fact", "rules": [ids]}`) gives one break for each rule, with `asks` and `within` empty."""
    out: list[Rec] = []
    for b in rec_list(stored.get("breaks")):
        if "rule" in b:
            out.append({"facts": as_list(strs(b, "facts")), "rule": text(b, "rule"), "asks": text(b, "asks"), "within": text(b, "within")})
        else:
            out += [{"facts": [text(b, "fact")], "rule": r, "asks": "", "within": ""} for r in strs(b, "rules")]
    return out


def _kept(stored: Sequence[Rec], ids: Sequence[str]) -> list[Rec]:
    """The stored breaks of a failed batch: each with the facts of the batch only."""
    return [{**b, "facts": as_list(mine)} for b in stored if (mine := [i for i in strs(b, "facts") if i in ids])]


def _same(b: Rec) -> tuple[str, str, str]:
    """What makes two breaks one commitment: the rule and the words of `asks`, lower-cased with spaces collapsed. A break with
    no words (an old answer) is its own."""
    asks = " ".join(text(b, "asks").lower().split())
    return text(b, "rule"), asks, "" if asks else ",".join(strs(b, "facts"))


def _joined(so_far: list[Rec], batch: Sequence[Rec]) -> list[Rec]:
    """The breaks of earlier batches with those of one more: a break that states a commitment an earlier batch already has (the same
    rule, the same words) joins it, with the first one's words. Breaks of one batch are never joined: the call said what it said."""
    before = {_same(b): b for b in reversed(so_far)}
    out = [*so_far]
    for b in batch:
        have = before.get(_same(b))
        if have is None:
            out.append({**b, "facts": as_list(dict.fromkeys(strs(b, "facts")))})
        else:
            have["facts"] = as_list(dict.fromkeys([*strs(have, "facts"), *strs(b, "facts")]))
    return out


def parse_groups(answer: str, rows: Sequence[tuple[str, str]]) -> list[list[int]]:
    """The groups of a JOIN answer as 0-based indexes into `rows` (rule id, side), ascending. A number out of range, or already in an
    earlier group, is dropped; a group left with a single entry, or mixing rules or sides (the code never joins those), is ignored."""
    used: set[int] = set()
    out: list[list[int]] = []
    for m in _GROUP.finditer(answer):
        nums = sorted({int(n.strip()[1:]) - 1 for n in m.group(1).split(",")})
        kept = [n for n in nums if 0 <= n < len(rows) and n not in used]
        if len(kept) >= 2 and len({rows[n] for n in kept}) == 1:
            used.update(kept)
            out.append(kept)
    return out


def _found_in(b: Rec, by_id: Mapping[str, Rec]) -> str:
    """Where a break was found, for the JOIN call: up to three of its statements with their source, and how many there are."""
    ids = strs(b, "facts")
    shown = " / ".join(f"{_source(by_id[i])}: {_flat(text(by_id[i], 'text'))}" for i in ids[:3])
    return shown + (f" (and {len(ids) - 3} more)" if len(ids) > 3 else "")


async def _join_same(breaks: list[Rec], stmts: Sequence[Rec], on: Sequence[Rule], *, run: Executor) -> list[Rec]:
    """The breaks with those that are one commitment joined. Only the breaks of a rule with two or more are shown to one extra call
    (`JOIN_SYSTEM`); a failed call leaves them as they are. A joined break has all the facts in bid order and the words of its first."""
    count: dict[str, int] = {}
    for b in breaks:
        count[text(b, "rule")] = count.get(text(b, "rule"), 0) + 1
    shown = [b for b in breaks if count[text(b, "rule")] > 1]
    if not shown:
        return breaks
    order = {text(f, "fact_id"): n for n, f in enumerate(stmts)}
    by_id = {text(f, "fact_id"): f for f in stmts}
    names = {r.id: f"{r.id} {_flat(r.name)}" for r in on}
    firsts = [by_id[strs(b, "facts")[0]] for b in shown]
    rows = [(text(b, "rule"), _side(f)) for b, f in zip(shown, firsts, strict=True)]
    lines = "\n".join(f"E{n}|{names[r]}|{side}|{_flat(text(b, 'asks')) or '(no words)'}|{_found_in(b, by_id)}"
                      for n, (b, (r, side)) in enumerate(zip(shown, rows, strict=True), start=1))
    [got] = await run.run_round([CallSpec("POLICY-JOIN", "policy", f"TASK POLICY-JOIN\n\nEXCEPTIONS:\n{lines}", JOIN_MAX_OUTPUT_TOKENS,
                                          effort="medium", system=JOIN_SYSTEM)])
    if got.record.status == "failed":
        return breaks
    groups = parse_groups(got.text, rows)
    heads = {id(shown[g[0]]): g for g in groups}
    gone = {id(shown[n]) for g in groups for n in g[1:]}
    out: list[Rec] = []
    for b in breaks:
        if id(b) in gone:
            continue
        ids = {i for n in heads.get(id(b), []) for i in strs(shown[n], "facts")}
        out.append({**b, "facts": as_list(sorted(ids, key=lambda i: order.get(str(i), len(order))))} if ids else b)
    return out


def _batch_breaks(batch: Sequence[Rec], answer: str, on: Sequence[Rule]) -> list[Rec]:
    return [{"facts": as_list(text(batch[n - 1], "fact_id") for n in ln.statements), "rule": on[ln.rule - 1].id, "asks": ln.asks, "within": ln.within}
            for ln in parse_breaks(answer, len(batch), len(on))]


def _rule_view(r: Rule) -> Rec:
    return {"id": r.id, "name": r.name, "words": r.words, "approver": r.approver, "no_exceptions": r.no_exceptions}


def _upper(s: str) -> str:
    return s[:1].upper() + s[1:]


def _options(r: Rule, asks: str, within: str, *, side: str) -> list[ConflictOption]:
    """What can be answered. The buyer's question for "Ask the buyer" is `text`: the buyer-questions file takes it."""
    buyer = side == "buyer"
    effect = words.POLICY_DECLINE_EFFECT if buyer else words.POLICY_EFFECT
    instead = f"offer {within}" if buyer else f"change our plan to {within}"
    ask = option(ASK_LABEL, f"Would {within} be acceptable?" if buyer else "", question=True)
    if r.no_exceptions or not r.approver:
        return [option(f"Follow our rule: {instead}", effect=effect), ask]  # the rule's words are on the card, from `rule`
    return [option(f"Approved by {r.approver}: " + (f"accept {asks}" if buyer else f"go ahead with {asks}"), effect=words.POLICY_EFFECT),
            option(f"Declined by {r.approver}: {instead}", effect=effect), ask]


def _wording(r: Rule, side: str, doc: str, *, places: int, asks: str, within: str) -> tuple[str, str]:
    """The title and the description of the card."""
    buyer = side == "buyer"
    title = f"{_upper(asks)}; our rule: {within}" if buyer else f"Our plan: {asks}; our rule: {within}"
    allows = f"Our rule \"{r.name}\" allows {within}; {r.approver} must approve going further." if r.approver and not r.no_exceptions \
        else f"Our rule \"{r.name}\" allows {within} and no exceptions."
    said = _upper(f"{doc} asks for {asks}.") if buyer else f"Our plan is {asks}."
    return title, f"{said}{f' It says so in {places} places.' if places > 1 else ''} {allows}"


def _signoff_options(r: Rule, asks: str, *, side: str) -> list[ConflictOption]:
    """The options of a sign-off break (the rule sets no limit): the approver's yes or no, or the question for the buyer."""
    buyer = side == "buyer"
    ask = option(ASK_LABEL, f"Is {asks} required as written?" if buyer else "", question=True)
    if r.no_exceptions or not r.approver:
        return [option(f"Follow our rule: don't commit to {asks}" if buyer else "Follow our rule: change our plan",
                       effect=words.POLICY_DECLINE_EFFECT if buyer else words.POLICY_EFFECT), ask]
    if buyer:
        return [option(f"{r.approver} agrees: commit to {asks}", effect=words.POLICY_EFFECT),
                option(f"{r.approver} says no: don't commit to {asks} as written", effect=words.POLICY_DECLINE_EFFECT), ask]
    return [option(f"{r.approver} agrees: go ahead with {asks}", effect=words.POLICY_EFFECT),
            option(f"{r.approver} says no: change our plan", effect=words.POLICY_EFFECT), ask]


def _signoff_wording(r: Rule, side: str, doc: str, *, places: int, asks: str) -> tuple[str, str]:
    """The title and the description of the card of a sign-off break."""
    buyer = side == "buyer"
    free = r.no_exceptions or not r.approver
    tail = "our rule does not allow it" if free else f"needs sign-off from {r.approver}"
    title = f"{_upper(asks)}: {tail}" if buyer else f"Our plan: {asks}: {tail}"
    rule = f"Our rule \"{r.name}\" does not allow it." if free else f"Our rule \"{r.name}\" needs approval from {r.approver} before we commit."
    said = _upper(f"{doc} asks for {asks}.") if buyer else f"Our plan is {asks}."
    return title, f"{said}{f' It says so in {places} places.' if places > 1 else ''} {rule}"


def _card(b: Rec, facts: Sequence[Rec], rule: Rule, *, names: Mapping[str, str]) -> Conflict:
    """The conflict of one break: its current facts (`facts`, not empty), the rule as it is now."""
    first = facts[0]
    side = _side(first)
    asks = text(b, "asks") or clip(text(first, "text"), WORDS)
    old = not text(b, "asks")  # an answer of the old shape: no words, so the statement and the rule's own words
    within = clip(rule.words, WORDS) if old else text(b, "within")
    doc = names.get(text(first, "doc_id"), "Our notes" if side == "ours" else "the buyer")
    if within:
        title, says = _wording(rule, side, doc, places=len(facts), asks=asks, within=within)
        options = _options(rule, asks, within, side=side)
    else:
        title, says = _signoff_wording(rule, side, doc, places=len(facts), asks=asks)
        options = _signoff_options(rule, asks, side=side)
    reason = f"company rule {rule.id}"
    made = document_conflict("policy", reason, text(first, "doc_id"), fact_ids=[text(f, "fact_id") for f in facts], title=title,
                             description=says, options=options)
    return replace(made, id=conflict_id([text(first, "fact_id")], reason), rule=_rule_view(rule))  # fixed by the first statement: a repeat added later joins the card


def conflicts(facts: Sequence[Rec], stored: Mapping[str, Json], rules: Sequence[Rule], *, names: Mapping[str, str]) -> list[Conflict]:
    """The company-rule conflicts of a stored answer: one for each break (a commitment and a rule), with the statements of it that
    are current, while the rule still exists and is on (its name, words and approver are the rule's now). The ID is fixed by the
    first of the statements and the rule, so a choice stays attached when anything else changes. `names`: doc ID -> the name the
    page shows."""
    by_id = {text(f, "fact_id"): f for f in facts}
    live = {r.id: r for r in rules_on(rules)}
    out: list[Conflict] = []
    for b in entries(stored):
        mine = [f for i in strs(b, "facts") if (f := by_id.get(i)) is not None and _current(f)]
        rule = live.get(text(b, "rule"))
        if mine and rule is not None:
            out.append(_card(b, mine, rule, names=names))
    return out


__all__ = ["JOIN_SYSTEM", "POLICY_SYSTEM", "Line", "check_policy", "conflicts", "entries", "is_stale", "parse_breaks", "parse_groups", "policy_prompt", "policy_task", "statements"]
