"""GROUP across a bid: which facts of one category state the same point, and which are items of one list.

GROUP runs once per bid, per category, over the bid's facts (replaced ones too, so a restated rule groups with the one it
replaced). A point the RFP and an addendum both state becomes one "same" group, shown once under the governing fact. Group
IDs hash the bid. A "same" group whose numbers and dates differ is not the same point: `apply_groups` keeps it as
"Related statements". A wrong "same" hides a real change, so we lean towards not grouping.

Every model answer is stored by the caller (`answers/groups.json`) and never asked for twice: a category whose fact IDs are
the ones the stored answer was given for is not asked again, and a call that failed stores nothing, so the next run asks.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping, Sequence

from ..domain import ids as _ids
from ..domain.records import Rec, is_q, is_replaced, rec_list, strs, text
from ..domain.types import Json
from ..extract import CallSpec, Config, Executor
from ..llm import LLMClient
from ..playbooks.definitions import definition
from ..text import values

GROUP_MAX_OUTPUT_TOKENS = 4000
GROUP_MIN_FACTS = 4  # a category with fewer facts is not worth a call

GROUP_SYSTEM = """You tidy a list of facts taken from an RFP for a bid manager, who reads them as a list.

The list is hard to read for two reasons:
- The same point appears more than once, because the RFP states it in more than one place.
- The items of one list or table appear as separate lines that differ only in the item.

You group such lines. You never rewrite, drop, or add a fact.

INPUT
Lines in the form: number|page|fact. All are facts of one category.

OUTPUT
One line per group:
SAME|numbers
LIST|title|numbers
numbers is a comma-separated list of line numbers, at least two.
- SAME: the lines state one and the same point. Any one of them could stand for the others with nothing lost: same parties, same dates, same amounts, same conditions.
- LIST: the lines are items of one list. They share a frame and differ in the item named. The title says what the list is, in under 8 words, for example: Required insurance coverages.
A line belongs to at most one group. Do not group lines only because they share a topic. A line that stands alone is not written.
After the last group write: END|number of groups. If there is none, write only: END|0"""


def group_task(code: str, facts: Sequence[Rec], doc_labels: Mapping[str, str]) -> str:
    """The GROUP task. `doc_labels` (fact ID -> "d2"): page numbers repeat from one document to the next, so each line's
    page field starts with its document."""
    def page(f: Rec) -> str:
        cites = rec_list(f.get("citations"))
        label = text(cites[0], "page_label") if cites else ""
        return " ".join(x for x in (doc_labels.get(text(f, "fact_id"), ""), f"p.{label}" if label else "") if x)

    lines = "\n".join(f"{n}|{page(f)}|{text(f, 'text').replace('|', '/')}" for n, f in enumerate(facts, start=1))
    return f"TASK GROUP\nCategory: {definition(code).split(':', 1)[0]}\n\n{lines}"


def _members(numbers: str, count: int, taken: set[int]) -> list[int]:
    out: list[int] = []
    for x in numbers.split(","):
        x = x.strip()
        if x.isdigit() and 1 <= int(x) <= count and int(x) not in taken and int(x) not in out:
            out.append(int(x))
    return out


def parse_groups(answer: str, count: int) -> list[tuple[str, str, list[int]]]:
    """(kind, title, 1-based line numbers) per group. A line stays in the first group that names it; a group left with
    fewer than two lines is dropped."""
    out: list[tuple[str, str, list[int]]] = []
    taken: set[int] = set()
    for line in answer.splitlines():
        p = [x.strip() for x in line.split("|")]
        kind = p[0].upper()
        if kind == "SAME" and len(p) >= 2:
            title, numbers = "", p[1]
        elif kind == "LIST" and len(p) >= 3:
            title, numbers = " ".join(p[1].split()), p[2]
        else:
            continue
        members = _members(numbers, count, taken)
        if len(members) >= 2 and (kind == "SAME" or title):
            taken.update(members)
            out.append((kind.lower(), title, members))
    return out


def apply_groups(records: Sequence[Rec], groups: Sequence[tuple[str, str, list[Rec]]], scope: str) -> None:
    """Write group_id, group_kind and group_title on the member facts.

    A "same" group whose members do not hold the same numbers and dates is not the same point: it is kept as a list, so
    nothing is hidden behind another fact."""
    for r in records:
        r.update({"group_id": "", "group_kind": "", "group_title": ""})
    for kind, title, members in groups:
        if kind == "same" and len({frozenset(values(text(m, "text"))) for m in members}) > 1:
            kind, title = "list", "Related statements"
        gid = _ids.group_id(scope, kind, (text(m, "fact_id") for m in members))
        for m in members:
            m.update({"group_id": gid, "group_kind": kind, "group_title": title or text(members[0], "text")})


def eligible(facts: Sequence[Rec]) -> dict[str, list[Rec]]:
    """Per category, the bid's facts (replaced ones too) for each category with `GROUP_MIN_FACTS` or more current facts
    from two or more documents. A contradiction (Q) cites facts; it is not one of the bid's statements."""
    by_code: dict[str, list[Rec]] = {}
    for f in facts:
        if not is_q(f):
            by_code.setdefault(text(f, "category"), []).append(f)
    out = {}
    for code, fs in by_code.items():
        current = [f for f in fs if not is_replaced(f)]
        if len(current) >= GROUP_MIN_FACTS and len({text(f, "doc_id") for f in current}) >= 2:
            out[code] = fs
    return out


def group_prompt(code: str) -> str:
    """Which wording GROUP is asked with for one category: the system prompt and the task with no facts."""
    return _ids.prompt_hash(GROUP_SYSTEM, group_task(code, [], {}))


def _answer_json(code: str, fs: Sequence[Rec], answer: str) -> Rec:
    groups: list[Json] = [{"kind": k, "title": t, "fact_ids": [text(fs[n - 1], "fact_id") for n in ns]}
                          for k, t, ns in parse_groups(answer, len(fs))]
    return {"fact_ids": [*sorted(text(f, "fact_id") for f in fs)], "groups": groups, "prompt": group_prompt(code)}


def _plan(facts: Sequence[Rec], stored: Mapping[str, Json] | None, asking: bool) -> tuple[Rec, list[tuple[str, list[Rec]]]]:
    """The categories whose stored answer still holds, and the ones to ask about."""
    old = (stored or {}).get("categories")
    old_by = old if isinstance(old, dict) else {}
    categories: Rec = {}
    todo: list[tuple[str, list[Rec]]] = []
    for code, fs in eligible(facts).items():
        had = old_by.get(code)
        if isinstance(had, dict) and had.get("fact_ids") == sorted(text(f, "fact_id") for f in fs):
            categories[code] = had
        elif asking:
            todo.append((code, fs))
    return categories, todo


async def group_bid(facts: Sequence[Rec], bid_id: str, client: LLMClient | None, *, cfg: Config | None = None,
                    stored: Mapping[str, Json] | None = None) -> Rec:
    """One GROUP call per eligible category over the bid's facts. Returns what `groups.json` holds:
    `{"bid_id", "categories": {code: {"fact_ids": [...], "groups": [{"kind", "title", "fact_ids"}], "prompt"}},
    "asked": [codes], "calls": [...]}`. A category whose fact IDs are the ones the stored answer was given for is not
    asked again; a call that failed stores nothing, so the next run asks again. With no client nothing is asked and the
    stored answers stay."""
    categories, todo = _plan(facts, stored, client is not None)
    asked: list[Json] = []
    out: Rec = {"bid_id": bid_id, "categories": categories, "asked": asked, "calls": []}
    if not todo or client is None:
        return out
    run = Executor(client, cfg or Config(), system="", document="")  # every GROUP call has its own system prompt
    labels = {text(f, "fact_id"): f"d{f['doc_no']}" for f in facts if f.get("doc_no")}

    async def ask(code: str, fs: list[Rec]) -> tuple[str, list[Rec], str, bool]:
        spec = CallSpec(f"GROUP.{code}", "group", group_task(code, fs, labels), GROUP_MAX_OUTPUT_TOKENS, system=GROUP_SYSTEM)
        done = await run.run(spec)
        return code, fs, done.text, done.record.status == "failed"

    for code, fs, answer, failed in await asyncio.gather(*(ask(c, fs) for c, fs in todo)):
        if not failed:
            asked.append(code)
            categories[code] = _answer_json(code, fs, answer)
    out["calls"] = [c.to_json() for c in run.records]
    return out


def apply_stored_groups(records: Sequence[Rec], stored: Mapping[str, Json], bid_id: str) -> None:
    """Write the stored groups on `records`. Every record's group is cleared first. A group with fewer than two facts
    left is ignored."""
    by_id = {text(r, "fact_id"): r for r in records}
    cats = stored.get("categories")
    found: list[tuple[str, str, list[Rec]]] = []
    for cat in (cats.values() if isinstance(cats, dict) else []):
        for g in rec_list(cat.get("groups")) if isinstance(cat, dict) else []:
            members = [by_id[i] for i in strs(g, "fact_ids") if i in by_id]
            if len(members) >= 2:
                found.append((text(g, "kind"), text(g, "title"), members))
    apply_groups(records, found, bid_id)


__all__ = ["GROUP_SYSTEM", "apply_groups", "apply_stored_groups", "eligible", "group_bid", "group_prompt", "group_task", "parse_groups"]
