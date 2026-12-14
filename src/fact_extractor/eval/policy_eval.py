"""POLICY on made-up statements with a known answer (evals/policy/cases.yaml, `fact-extractor eval policy`).

A cases file is a list of groups, one per made-up deal: its rules and its cases (a statement, its side, and the rules it
breaks, `[]` when none). Each group is one `policy.check_policy` call over all its statements, with all its rules on, as the
bid's build asks. The answer is scored per (statement, rule) pair: a break found, a break missed, a card that should not be.
`listing` loads, validates and shows the task text with no model call; `run` spends API tokens. Nothing here reads the environment.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from ..bid import policy
from ..company.rules import Rule
from ..domain.records import Rec, items, rec_list, rec_of, strs, text
from ..domain.types import Json
from ..llm import LLMClient

__all__ = ["Case", "CaseError", "Group", "Result", "Score", "listing", "load", "report", "run", "score", "to_json"]

SIDES = ("buyer", "ours")


class CaseError(Exception):
    """The cases file is not usable."""


@dataclass(frozen=True)
class Case:
    id: str
    side: str
    text: str
    breaks: tuple[str, ...]
    why: str
    arguable: bool = False  # a person could fairly label it either way; reported apart from the firm cases
    together: str = ""  # cases of one group with the same label state one commitment: expected as ONE break covering them all


@dataclass(frozen=True)
class Group:
    deal: str
    rules: tuple[Rule, ...]
    cases: tuple[Case, ...]


@dataclass(frozen=True)
class Result:
    case: Case
    deal: str
    got: tuple[str, ...]
    extra: dict[str, Json] = field(default_factory=dict)  # what the stored break holds beyond `fact`, `facts` and `rules`
    entry: tuple[str, ...] = ()  # the facts of the stored break this case came back in (empty: no break)

    @property
    def passed(self) -> bool:
        return set(self.got) == set(self.case.breaks)


@dataclass(frozen=True)
class Score:
    found: int  # breaks expected and given
    missed: int  # breaks expected and not given
    false_cards: int  # breaks given and not expected

    @property
    def precision(self) -> float | None:
        return self.found / (self.found + self.false_cards) if self.found + self.false_cards else None

    @property
    def recall(self) -> float | None:
        return self.found / (self.found + self.missed) if self.found + self.missed else None


def _need(rec: Rec, key: str, where: str) -> str:
    value = rec.get(key)
    if not isinstance(value, str) or not value.strip():
        raise CaseError(f"{where}: `{key}` is missing or empty")
    return value.strip()


def _rule(raw: Json, deal: str, seen: set[str]) -> Rule:
    rec = rec_of(raw)
    rid = _need(rec, "id", f"{deal}: a rule")
    where = f"{deal}: rule {rid}"
    if rid in seen:
        raise CaseError(f"{where}: the ID is used twice in the group")
    seen.add(rid)
    none = rec.get("no_exceptions") is True
    approver = text(rec, "approver").strip()
    if none == bool(approver):
        raise CaseError(f"{where}: a rule has an approver or `no_exceptions: true`, not both and not neither")
    return Rule(rid, _need(rec, "name", where), _need(rec, "words", where), approver, none, True, "")


def _case(raw: Json, rule_ids: set[str], seen: set[str]) -> Case:
    rec = rec_of(raw)
    cid = _need(rec, "id", "a case")
    if cid in seen:
        raise CaseError(f"{cid}: the ID is used twice in the file")
    seen.add(cid)
    side = text(rec, "side")
    if side not in SIDES:
        raise CaseError(f"{cid}: side is {side!r}, not buyer or ours")
    if not isinstance(rec.get("breaks"), list):
        raise CaseError(f"{cid}: `breaks` is a list of rule IDs ([] when nothing breaks)")
    breaks = tuple(strs(rec, "breaks"))
    unknown = [b for b in breaks if b not in rule_ids]
    if unknown or len(breaks) != len(items(rec, "breaks")):
        raise CaseError(f"{cid}: breaks names {unknown or 'a value that is no rule ID'}, not a rule of its group ({sorted(rule_ids)})")
    arguable = rec.get("arguable", False)
    if not isinstance(arguable, bool):
        raise CaseError(f"{cid}: `arguable` is true or false")
    together = rec.get("together", "")
    if not isinstance(together, str):
        raise CaseError(f"{cid}: `together` is a label")
    return Case(cid, side, _need(rec, "text", cid), breaks, _need(rec, "why", cid), arguable, together.strip())


def _group(raw: Json, seen: set[str]) -> Group:
    rec = rec_of(raw)
    deal = _need(rec, "deal", "a group")
    rule_ids: set[str] = set()
    rules = tuple(_rule(r, deal, rule_ids) for r in items(rec, "rules"))
    if not rules or not items(rec, "cases"):
        raise CaseError(f"{deal}: a group needs `rules` and `cases`")
    cases = tuple(_case(c, rule_ids, seen) for c in items(rec, "cases"))
    _check_together(deal, cases)
    return Group(deal, rules, cases)


def _check_together(deal: str, cases: Sequence[Case]) -> None:
    """Cases with one label are two or more, break the same rules, and break at least one."""
    labels: dict[str, list[Case]] = {}
    for c in cases:
        if c.together:
            labels.setdefault(c.together, []).append(c)
    for label, cs in labels.items():
        if len(cs) < 2 or not cs[0].breaks or any(set(c.breaks) != set(cs[0].breaks) for c in cs):
            raise CaseError(f"{deal}: `together: {label}` needs two or more cases that break the same rules, and break one")


def load(path: str | Path) -> list[Group]:
    """The groups of a cases file; a problem in it raises `CaseError` naming the group or case."""
    import yaml

    data: Json = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    groups = items(rec_of(data), "groups")
    if not groups:
        raise CaseError("a cases file needs a list of `groups`")
    seen: set[str] = set()
    return [_group(g, seen) for g in groups]


def facts_of(group: Group) -> list[Rec]:
    """The cases as the facts `policy.statements` keeps: a buyer term is level 1, our plan level 3."""
    return [{"fact_id": c.id, "doc_id": "eval", "doc_no": 1 if c.side == "buyer" else 2, "level": 1 if c.side == "buyer" else 3,
             "category": "C", "text": c.text, "citations": [{"id": f"p1.{n}", "page": 1, "page_label": "1"}]}
            for n, c in enumerate(group.cases, start=1)]


def listing(groups: Sequence[Group]) -> str:
    """Each group's cases and the task text its call would send; no model call."""
    out = [f"{len(groups)} groups, {sum(len(g.cases) for g in groups)} cases, "
           f"{sum(len(c.breaks) for g in groups for c in g.cases)} expected breaks"]
    for g in groups:
        out += ["", f"== {g.deal} ({len(g.cases)} cases, {len(g.rules)} rules) ==", policy.policy_task(g.rules, facts_of(g))]
    return "\n".join(out)


def _entries(answer: Rec) -> list[tuple[tuple[str, ...], tuple[str, ...], dict[str, Json]]]:
    """The stored breaks as (facts, rules, other keys); an entry names one `fact` or a list of `facts`."""
    out = []
    for b in rec_list(answer.get("breaks")):
        facts = tuple(strs(b, "facts")) or ((text(b, "fact"),) if text(b, "fact") else ())
        out.append((facts, tuple(strs(b, "rules")), {k: v for k, v in b.items() if k not in ("fact", "facts", "rules")}))
    return out


async def _ask(group: Group, client: LLMClient) -> list[Result]:
    entries = _entries(await policy.check_policy(facts_of(group), group.rules, client))
    out: list[Result] = []
    for c in group.cases:
        mine = [e for e in entries if c.id in e[0]]
        got = tuple(dict.fromkeys(r for e in mine for r in e[1]))
        out.append(Result(c, group.deal, got, mine[0][2] if mine else {}, mine[0][0] if mine else ()))
    return out


async def run(groups: Sequence[Group], client: LLMClient) -> list[Result]:
    """One POLICY call per group, over all its statements and all its rules."""
    out: list[Result] = []
    for g in groups:
        out += await _ask(g, client)
    return out


def score(results: Sequence[Result]) -> Score:
    found = sum(len(set(r.case.breaks) & set(r.got)) for r in results)
    return Score(found, sum(len(set(r.case.breaks) - set(r.got)) for r in results),
                 sum(len(set(r.got) - set(r.case.breaks)) for r in results))


def _labels(results: Sequence[Result]) -> dict[tuple[str, str], list[Result]]:
    out: dict[tuple[str, str], list[Result]] = {}
    for r in results:
        if r.case.together:
            out.setdefault((r.deal, r.case.together), []).append(r)
    return out


def _split(rs: Sequence[Result]) -> str:
    """How a `together` label came back: each case with the facts of its break, or no break."""
    return "; ".join(f"{r.case.id} -> " + (f"one break of {list(r.entry)}" if r.entry else "no break") for r in rs)


def _grouped(rs: Sequence[Result]) -> bool:
    return all(r.entry for r in rs) and len({r.entry for r in rs}) == 1 and set(rs[0].entry) == {r.case.id for r in rs}


def grouping(results: Sequence[Result]) -> list[tuple[str, bool, str]]:
    """Per `together` label: (label, whether all its facts came back in ONE break with no other facts, how they were split)."""
    return [(f"{deal}: {label}", _grouped(rs), _split(rs)) for (deal, label), rs in _labels(results).items()]


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.0%}"


def _line(r: Result) -> list[str]:
    head = f"{'PASS' if r.passed else 'FAIL'} {r.case.id} ({r.deal}, {r.case.side}): expected {list(r.case.breaks)}, got {list(r.got)}"
    out = [head]
    if not r.passed:
        out.append(f"     {r.case.why}")
    if r.extra:
        out.append(f"     also stored: {json.dumps(r.extra, ensure_ascii=False)}")
    return out


def _totals(label: str, results: Sequence[Result]) -> list[str]:
    s = score(results)
    return [f"{label}: cases passed {sum(r.passed for r in results)}/{len(results)}; true breaks found {s.found}, missed {s.missed}, "
            f"false cards {s.false_cards}; precision {_pct(s.precision)}, recall {_pct(s.recall)}"]


def report(results: Sequence[Result]) -> str:
    """The firm cases, their totals (these decide pass or fail), then the arguable cases listed apart with their own totals."""
    firm = [r for r in results if not r.case.arguable]
    arguable = [r for r in results if r.case.arguable]
    lines = [ln for r in firm for ln in _line(r)]
    if arguable:
        lines += ["", "Arguable cases (a person could label them either way; they do not decide pass or fail):"]
        lines += [ln for r in arguable for ln in _line(r)]
    lines += ["", *_totals("firm cases", firm)]
    if arguable:
        lines += _totals("arguable cases", arguable)
    lines += _totals("all cases", results)
    groups = grouping(results)
    if groups:
        lines += ["", "Grouping (statements of one commitment should come back as one break):"]
        lines += [f"{'PASS' if ok else 'FAIL'} {label}" + ("" if ok else f": {how}") for label, ok, how in groups]
        lines.append(f"Grouping: {sum(ok for _, ok, _ in groups)}/{len(groups)} labels came back as one break")
    return "\n".join(lines)


def _score_json(rs: Sequence[Result]) -> Json:
    s = score(rs)
    return {"cases": len(rs), "passed": sum(r.passed for r in rs), "found": s.found, "missed": s.missed,
            "false_cards": s.false_cards, "precision": s.precision, "recall": s.recall}


def to_json(results: Sequence[Result]) -> Json:
    rows: list[Json] = [{"case": r.case.id, "deal": r.deal, "side": r.case.side, "arguable": r.case.arguable, "passed": r.passed,
                         "expected": list(r.case.breaks), "got": list(r.got), "why": r.case.why, "extra": dict(r.extra)}
                        for r in results]
    return {"firm": _score_json([r for r in results if not r.case.arguable]),
            "arguable": _score_json([r for r in results if r.case.arguable]), "all": _score_json(results),
            "grouping": [{"label": label, "passed": ok, "split": how} for label, ok, how in grouping(results)], "cases": rows}
