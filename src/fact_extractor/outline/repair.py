"""Step 4b: check the draft outline and repair it.

The code checks (`findings.py`) run before the first turn and after every turn that changed something. The model review runs once,
before the first turn: one call over all parts (V1, two parts that are one, a part that is another's file) and one call a part
(V2, an item missing a place or in the wrong one). Each finding of the review is checked by code (the parts and items exist, the item
sits where the finding says, the quote is in the buyer's documents); an entry that fails is dropped and listed, never repaired.
Then the repair agent gets up to REPAIR_TURNS turns to settle the open findings with the tools (`edits.py`).
"""

from __future__ import annotations

import asyncio
from collections import Counter
from dataclasses import dataclass, field

from ..domain.records import Rec, as_list, items, rec_of, recs, strs, sub, text
from ..domain.types import Json
from ..matrix.model import WHOLE
from .asking import Asker
from .draft import FINDING_LINES, REPAIR_TURNS, Draft, cell, fid
from .edits import apply
from .findings import add_model_findings, open_findings, refresh
from .gather import one_line
from .shaping import labels_of
from .texts import P_REPAIR, P_REVIEW, REPAIR, REVIEW_ALL, REVIEW_PART

REVIEW_AT_ONCE = 6  # part reviews asked at the same time
CHANGE_FIELDS = ("turn", "tool", "finding", "reason", "did", "buyer_words", "found_in")


# ---- what the agent and the reviewers are shown
def message(draft: Draft, turn: int, last: list[str]) -> str:
    """The repair turn's message: the parts, the open findings, the items they name, the headings, and the results of the last turn."""
    L = [f"TURN {turn} OF {REPAIR_TURNS}", "", "THE PARTS, in order (key | title | kind | buyer's or proposed | items placed | returned as | "
                                                "the buyer's words)"]
    L += parts_lines(draft)
    L += groups_lines(draft) + files_lines(draft)
    op = open_findings(draft)
    L += ["", "OPEN FINDINGS (id | check | what | parts | items | the buyer's words it rests on)"]
    L += [f"{f['id']} | {f['check']} | {cell(f['what'])} | {', '.join(strs(f, 'parts')) or 'none'} | {', '.join(strs(f, 'labels')) or 'none'} | "
          f"{cell(f['evidence']) or 'none'}" for f in op] or ["(none)"]
    L += answer_lines(draft, op) + named_lines(draft, op)
    L += ["", "HEADINGS OF THE BUYER'S DOCUMENTS (ref | title)"] + [f"{r} | {cell(h.get('title'))}" for r, h in draft.heading_of.items()]
    L += ["", "RESULTS OF YOUR LAST TURN"] + (last or ["(none: this is your first turn)"])
    L += ["", "SETTLED FINDINGS (id | state)"]
    L += [f"{f['id']} | {f['state']}" for f in draft.findings.values() if f["state"] != "open"] or ["(none)"]
    return "\n".join(L)


def parts_lines(draft: Draft) -> list[str]:
    return [" | ".join([text(p, "key"), cell(p.get("title")), text(p, "kind"), "proposed" if p.get("proposed") else "buyer's",
                        str(len(draft.at(text(p, "key")))), cell("; ".join(draft.returned_names(text(p, "key"))) or "none"),
                        cell(p.get("buyer_words") or "none")]) for p in draft.parts]


def groups_lines(draft: Draft) -> list[str]:
    if not draft.groups:
        return []
    return ["", "GROUPS (key | title | parts in it)"] + [
        f"{g.get('key')} | {cell(g.get('title'))} | {', '.join(labels_of(g.get('parts')))}" for g in draft.groups]


def files_lines(draft: Draft) -> list[str]:
    if not draft.returned_as:
        return []
    return ["", "FILES PARTS ARE RETURNED AS (name | parts | why)"] + [
        f"{cell(q.get('name'))} | {', '.join(labels_of(q.get('parts')))} | {cell(q.get('why'))}" for q in draft.returned_files()]


def answer_lines(draft: Draft, op: list[Rec]) -> list[str]:
    """The customer's answer to the open findings that carry one (`answer.py`); nothing when none does."""
    given = [f for f in op if f.get("answer")]
    if not given:
        return []
    L = ["", "THE CUSTOMER'S ANSWER (finding | the question asked | the options shown | their answer)"]
    for f in given:
        a = sub(f, "answer")
        shown = "; ".join(f"{o['key']} {o['label']}" for o in recs(a, "options"))
        L.append(f"{f['id']} | {cell(a.get('question'))} | {cell(shown)} | {cell(a.get('text'))}")
    return L


def named_lines(draft: Draft, op: list[Rec]) -> list[str]:
    """The items the open findings name, with every place and the matrix hint."""
    named = list(dict.fromkeys(lab for f in op for lab in strs(f, "labels")))
    L = ["", "ITEMS NAMED IN THE FINDINGS (label | every place it sits now | the heading it comes from | text | compliance matrix says)"]
    for lab in named[:FINDING_LINES]:
        info = draft.items_info.get(lab, {})
        L.append(f"{lab} | {cell(draft.where_text(lab))} | {cell(info.get('heading') or 'heading not known')} | {cell(info.get('text', ''))[:500]} | "
                 f"{cell(info.get('hint') or 'nothing')}")
    if len(named) > FINDING_LINES:
        L.append(f"... and {len(named) - FINDING_LINES} more items named in the findings, not shown")
    if not named:
        L.append("(none)")
    return L


def review_all_input(draft: Draft) -> str:
    """What the all-parts reviewer reads: every part, its kind, what it is returned as and the buyer's words for it."""
    L = ["THE PARTS, in order (key | title | kind | buyer's or proposed | returned as | the buyer's words)"]
    for p in draft.parts:
        L.append(" | ".join([text(p, "key"), cell(p.get("title")), text(p, "kind"), "proposed" if p.get("proposed") else "buyer's",
                             cell("; ".join(draft.returned_names(text(p, "key"))) or "none"), cell(p.get("buyer_words") or "none")]))
    return "\n".join(L)


def review_part_input(draft: Draft, p: Rec) -> str:
    """What the placing step had, and the result: the part, the other parts with the buyer's words, and for each item placed here
    its heading, its compliance-matrix hint and every place it sits now."""
    k = text(p, "key")
    L = ["THE PART", " | ".join([k, cell(p.get("title")), text(p, "kind"), "proposed" if p.get("proposed") else "buyer's"]),
         f"RETURNED AS: {'; '.join(draft.returned_names(k)) or 'none'}", f"THE BUYER'S WORDS FOR IT: {cell(p.get('buyer_words') or 'none')}", "",
         "ITEMS PLACED IN IT (label | kind | the heading it comes from | text | compliance matrix says | sits now at)"]
    for lab in draft.at(k):
        info = draft.items_info.get(lab, {})
        if info.get("kind") == "criterion":
            continue  # the reviewer is not shown criteria as items: they are decided for a whole part
        L.append(f"{lab} | {info.get('kind', '')} | {cell(info.get('heading') or 'heading not known')} | {cell(info.get('text', ''))[:500]} | "
                 f"compliance matrix says: {cell(info.get('hint') or 'nothing')} | sits now at: {cell(draft.where_text(lab))}")
    L += ["", "THE OTHER PARTS (key | title | kind | the buyer's words)"]
    L += [f"{text(q, 'key')} | {cell(q.get('title'))} | {text(q, 'kind')} | {cell(q.get('buyer_words') or 'none')}"
          for q in draft.parts if text(q, "key") != k]
    return "\n".join(L)


# ---- the model review
async def review(asker: Asker, draft: Draft) -> list[Rec]:
    """V1 and V2: the model checks, run once. Their findings are validated here; an entry that is not valid is dropped and returned."""
    first, rest = await ask_reviews(asker, draft)
    dropped: list[Rec] = []
    found = same_findings(draft, first, dropped) + file_findings(draft, first, dropped)
    found += part_findings(draft, rest, dropped)
    add_model_findings(draft, found)
    return dropped


async def ask_reviews(asker: Asker, draft: Draft) -> tuple[Rec | None, list[tuple[Rec, Rec | None]]]:
    """The all-parts review and one review a part that has items, asked together (a few at a time)."""
    sem = asyncio.Semaphore(REVIEW_AT_ONCE)

    async def v1() -> Rec | None:
        return (await asker.call("4b-review-V1", REVIEW_ALL, review_all_input(draft), purpose=P_REVIEW))[0]

    async def v2(p: Rec) -> tuple[Rec, Rec | None]:
        async with sem:
            return p, (await asker.call(f"4b-review-{text(p, 'key')}", REVIEW_PART, review_part_input(draft, p), purpose=P_REVIEW))[0]

    first = asyncio.create_task(v1())
    rest = await asyncio.gather(*(v2(p) for p in draft.parts if draft.at(text(p, "key"))))
    return await first, list(rest)


def same_findings(draft: Draft, first: Rec | None, dropped: list[Rec]) -> list[Rec]:
    """M1: two parts that are the same thing."""
    found: list[Rec] = []
    keys = draft.keys()
    for e in items(first or {}, "same"):
        ps = e.get("parts") if isinstance(e, dict) else None
        if not (isinstance(ps, list) and len(ps) == 2 and all(isinstance(x, str) and x in keys for x in ps) and ps[0] != ps[1]) \
                or not isinstance(e, dict):
            dropped.append({"check": "M1", "entry": e, "why": "not two different part keys that exist"})
            continue
        a, b = labels_of(ps)
        found.append({"id": fid("M1", ps), "check": "M1", "parts": [a, b], "labels": [], "evidence": cell(e.get("why", "")),
                      "what": f"{draft.name(a)} and {draft.name(b)} look like the same thing" + not_certain(e)})
    return found


def file_findings(draft: Draft, first: Rec | None, dropped: list[Rec]) -> list[Rec]:
    """M2: a part that is the file another part is answered in."""
    found: list[Rec] = []
    keys = draft.keys()
    for e in items(first or {}, "file_of"):
        fl = e.get("file") if isinstance(e, dict) else None
        ps = e.get("parts") if isinstance(e, dict) else None
        if not (isinstance(fl, str) and fl in keys and isinstance(ps, list) and ps and all(isinstance(x, str) and x in keys and x != fl for x in ps)) \
                or not isinstance(e, dict):
            dropped.append({"check": "M2", "entry": e, "why": "file or parts is not an existing part key"})
            continue
        names = labels_of(ps)
        found.append({"id": fid("M2", [fl, *names]), "check": "M2", "parts": [fl, *names], "labels": [], "evidence": cell(e.get("why", "")),
                      "what": f"{draft.name(fl)} looks like the file that answers {', '.join(names)}, so it should not be a part of its own"
                              + not_certain(e)})
    return found


def not_certain(e: Rec) -> str:
    return "" if e.get("certain") is not False else " (not certain)"


@dataclass
class Entry:
    """One entry of a part review, as the model wrote it."""

    label: Json
    action: Json
    to: Json  # "" when the model gave none
    raw: Json

    def checked(self) -> Checked | None:
        """The entry with its three fields as texts, or None when one is not."""
        if isinstance(self.label, str) and isinstance(self.action, str) and isinstance(self.to, str):
            return Checked(self.label, self.action, self.to)
        return None


@dataclass
class Checked:
    """An entry whose label, action and to are texts."""

    label: str
    action: str
    to: str


@dataclass
class Group:
    """The items of one finding of the part review (the same part and the same target)."""

    labels: list[str] = field(default_factory=list)
    why: list[str] = field(default_factory=list)
    quotes: dict[str, Rec] = field(default_factory=dict)


def read_entry(e: Json) -> Entry:
    """The label, action and to of an entry (to is "" when the model gave none)."""
    if not isinstance(e, dict):
        return Entry(None, None, "", e)
    to = e.get("to")
    return Entry(e.get("label"), e.get("action"), "" if to is None else to, e)


def common_fault(draft: Draft, pk: str, c: Checked) -> str:
    """What is wrong with an entry whatever its action: "" when nothing."""
    if c.action not in ("add", "remove"):
        return f"action {c.action!r} is not add or remove"
    if c.label not in draft.placements:
        return f"{c.label} is not an item"
    if text(draft.items_info.get(c.label, {}), "kind") == "criterion":
        return f"{c.label} is a scoring criterion, not an item to move"
    if pk not in draft.places(c.label):
        return f"{c.label} is not placed at {pk}"
    if c.to == pk:
        return "to is the part itself"
    return ""


def add_fault(draft: Draft, c: Checked) -> str:
    if c.to not in draft.keys():
        return f"{c.to or 'to'} is not an existing part to add the item to"
    if c.to in draft.places(c.label):
        return f"{c.label} already sits at {c.to}"
    if WHOLE in draft.places(c.label):
        return f"{c.label} sits at the whole response, which stands alone"
    return ""


def remove_fault(draft: Draft, c: Checked) -> str:
    if c.to and c.to not in draft.keys():
        return f"{c.to} is not an existing part"
    if not c.to and len(draft.places(c.label)) < 2:
        return f"{c.label} has no other place, so it cannot be taken out without saying where it goes"
    return ""


def entry_fault(draft: Draft, pk: str, entry: Entry) -> tuple[str, Rec | None]:
    """(why the entry is dropped, None) or ("", the buyer's words and where they were found)."""
    c = entry.checked()
    if c is None:
        return "label, action or to is missing or is not text", None
    why = common_fault(draft, pk, c) or (add_fault(draft, c) if c.action == "add" else remove_fault(draft, c))
    if why:
        return why, None
    ok, ref = draft.find_quote(rec_of(entry.raw).get("buyer_words"))
    if not ok:
        return ref, None
    return "", {"buyer_words": one_line(text(rec_of(entry.raw), "buyer_words")), "found_in": ref}


def part_findings(draft: Draft, rest: list[tuple[Rec, Rec | None]], dropped: list[Rec]) -> list[Rec]:
    """M3 (an item also belongs at another part) and M4 (an item does not belong here), from the part reviews."""
    adds: dict[tuple[str, str], Group] = {}
    removes: dict[tuple[str, str], Group] = {}
    for p, ans in rest:
        pk = text(p, "key")
        for e in items(ans or {}, "findings"):
            entry = read_entry(e)
            c = entry.checked()
            why, ev = entry_fault(draft, pk, entry)
            if c is None or ev is None:
                dropped.append({"check": "M3" if entry.action == "add" else "M4", "part": pk, "entry": e, "why": why})
                continue
            add_to_group((adds if c.action == "add" else removes).setdefault((pk, c.to), Group()), c.label, ev, why=cell(rec_of(e).get("why", "")))
    return m3_findings(draft, adds) + m4_findings(draft, removes)


def add_to_group(g: Group, lab: str, ev: Rec, *, why: str) -> None:
    if lab not in g.labels:
        g.labels.append(lab)
        g.quotes[lab] = ev
        g.why.append(f'{lab}: "{ev["buyer_words"]}" ({why})')


def m3_findings(draft: Draft, adds: dict[tuple[str, str], Group]) -> list[Rec]:
    return [{"id": fid("M3", [frm, to]), "check": "M3", "parts": [frm, to], "labels": as_list(g.labels), "evidence": " ".join(g.why),
             "quotes": {lab: q for lab, q in g.quotes.items()},
             "what": f"{len(g.labels)} item(s) at {draft.name(frm)} are also answered at {draft.name(to)}, where they do not sit: "
                     "place them there as well"} for (frm, to), g in adds.items()]


def m4_findings(draft: Draft, removes: dict[tuple[str, str], Group]) -> list[Rec]:
    return [{"id": fid("M4", [frm, to]), "check": "M4", "parts": as_list([frm] + ([to] if to else [])), "labels": as_list(g.labels),
             "evidence": " ".join(g.why), "quotes": {lab: q for lab, q in g.quotes.items()},
             "what": f"{len(g.labels)} item(s) at {draft.name(frm)} do not belong there by the buyer's words"
                     + (f" (they belong at {draft.name(to)})" if to else "")} for (frm, to), g in removes.items()]


# ---- the repair loop
async def repair_outline(asker: Asker, draft: Draft) -> Rec:
    """Step 4b. Returns the "repair" part of the report."""
    before = draft.snapshot()
    refresh(draft)
    asker.say("Checking the outline")
    dropped = await review(asker, draft)
    refresh(draft)
    turns = await repair_turns(asker, draft)
    return report(draft, before, dropped, turns=turns)


async def repair_turns(asker: Asker, draft: Draft, *, step: str = "4b-repair", purpose: str = P_REPAIR,
                       saying: str = "Fixing what the check found") -> int:
    """The turns of the agent: it sees the findings and the results of its last turn, and answers with calls. Returns the turns used.
    The step, the purpose of the calls and the progress line are the run's own; the application of an answer (`answer.py`) gives its own."""
    last: list[str] = []
    turns = 0
    for turn in range(1, REPAIR_TURNS + 1):
        if not open_findings(draft):
            break
        asker.say(f"{saying} (turn {turn} of {REPAIR_TURNS})")
        ans, _ = await asker.call(f"{step}-{turn}", REPAIR, message(draft, turn, last), purpose=purpose)
        turns = turn
        calls = ans.get("calls") if ans is not None else None
        last = []
        if not isinstance(calls, list):
            asker.fault(f"{step}-{turn}", "the answer has no list of calls")
            last = ['your answer was not usable: send JSON only, exactly {"calls": [...]}; nothing was applied']
            continue
        if not calls:
            break
        last, edited = run_calls(draft, calls, turn)
        if edited:
            refresh(draft)
        give_up(draft, turn)
    return turns


def give_up(draft: Draft, turn: int) -> None:
    """A finding that calls named in two turns running and that is still open is "not settled": the loop goes on with the rest."""
    for f in open_findings(draft):
        turns = draft.named_in.get(text(f, "id"), [])
        if turn in turns and turn - 1 in turns:
            f["state"], f["reason"] = "not settled", "named by a call in two turns running and still open"


def run_calls(draft: Draft, calls: list[Json], turn: int) -> tuple[list[str], bool]:
    """Apply the calls of one turn in order. Returns what to tell the agent about each, and whether anything changed."""
    last: list[str] = []
    edited = False
    for n, call in enumerate(calls, 1):
        kind, result = apply(draft, call, turn)
        tool = call.get("tool") if isinstance(call, dict) else "?"
        if kind == "applied":
            edited = True
            last.append(f"call {n} {tool} applied: {result}")
        elif kind == "read":
            last.append(f"call {n} {tool} result: {result}")
        else:
            last.append(f"call {n} {tool} REFUSED: {result}")
    return last, edited


def report(draft: Draft, before: Rec, dropped: list[Rec], *, turns: int) -> Rec:
    """The "repair" part of the run's report: the findings and what was done about them."""
    fs = list(draft.findings.values())
    after = draft.snapshot()
    was, now = sub(before, "placements"), sub(after, "placements")
    moved = sum(1 for lab, e in now.items() if set(strs(rec_of(e), "places")) != set(strs(rec_of(was.get(lab)), "places")))
    return {"turns": turns, "findings": as_list(fs),
            "changes": [{k: c[k] for k in CHANGE_FIELDS if k in c} for c in draft.changes],
            "refusals": [{"turn": r["turn"], "call": r["call"], "message": r["message"]} for r in draft.refusals],
            "questions": as_list(draft.questions), "review_dropped": as_list(dropped),
            "parts_before": len(recs(before, "parts")), "parts_after": len(recs(after, "parts")),
            "moved_items": moved, "places_added": draft.n_added, "places_removed": draft.n_removed, "items_moved": draft.n_moved,
            "counts": {k: n for k, n in Counter(text(f, "state") for f in fs).items()}, "before_titles": titles(before), "after_titles": titles(after),
            "before": before, "after": after}


def titles(snapshot: Rec) -> list[Json]:
    """(key, title) of every part, as pairs."""
    return [[text(p, "key"), p.get("title")] for p in recs(snapshot, "parts")]
