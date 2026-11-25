"""TEMPORARY. The bid-level GROUP call: which facts of one category state the same point, and which are items of one
list. Moved out of units.py when per-document grouping was dropped (docs/rewrite/steps/03-extract.md); `bidgroup.py`
still runs it once per bid. Phase 3 replaces this module with `bid/group.py`."""

from __future__ import annotations

from .domain import ids as _ids
from .playbooks import definition
from .text import values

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


def group_task(code: str, facts: list[dict], doc_labels: dict[str, str] | None = None) -> str:
    """The GROUP task. `doc_labels` (fact ID -> "d2") is given across a bid: page numbers repeat
    from one document to the next, so each line's page field then starts with its document."""
    def page(f: dict) -> str:
        label = f["citations"][0]["page_label"] if f["citations"] else ""
        if doc_labels is None:
            return label
        return " ".join(x for x in (doc_labels.get(f["fact_id"], ""), f"p.{label}" if label else "") if x)

    lines = "\n".join(
        f"{n}|{page(f)}|{f['text'].replace('|', '/')}" for n, f in enumerate(facts, start=1)
    )
    return f"TASK GROUP\nCategory: {definition(code).split(':', 1)[0]}\n\n{lines}"


def parse_groups(text: str, count: int) -> list[tuple[str, str, list[int]]]:
    """(kind, title, 1-based line numbers) per group. A line stays in the first group that
    names it; a group left with fewer than two lines is dropped."""
    out: list[tuple[str, str, list[int]]] = []
    taken: set[int] = set()
    for line in text.splitlines():
        p = [x.strip() for x in line.split("|")]
        kind = p[0].upper()
        if kind == "SAME" and len(p) >= 2:
            title, numbers = "", p[1]
        elif kind == "LIST" and len(p) >= 3:
            title, numbers = " ".join(p[1].split()), p[2]
        else:
            continue
        members = []
        for x in numbers.split(","):
            x = x.strip()
            if x.isdigit() and 1 <= int(x) <= count and int(x) not in taken and int(x) not in members:
                members.append(int(x))
        if len(members) >= 2 and (kind == "SAME" or title):
            taken.update(members)
            out.append((kind.lower(), title, members))
    return out


def apply_groups(records: list[dict], groups: list[tuple[str, str, list[dict]]], doc_id: str) -> None:
    """Write group_id, group_kind and group_title on the member facts.

    A "same" group whose members do not hold the same numbers and dates is not the same
    point: it is kept as a list, so nothing is hidden behind another fact.
    """
    for r in records:
        r.update({"group_id": "", "group_kind": "", "group_title": ""})
    for kind, title, members in groups:
        if kind == "same" and len({frozenset(values(m["text"])) for m in members}) > 1:
            kind, title = "list", "Related statements"
        gid = _ids.group_id(doc_id, kind, (m["fact_id"] for m in members))
        for m in members:
            m.update({"group_id": gid, "group_kind": kind, "group_title": title or members[0]["text"]})
