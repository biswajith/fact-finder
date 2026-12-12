"""Step 4b: check the draft outline and repair it.

The code checks (`findings.py`) run before the first turn and after every turn that changed something. The model review runs once,
before the first turn: one call over all parts (V1, two parts that are one, a part that is another's file) and one call a part
(V2, an item missing a place or in the wrong one). Each finding of the review is checked by code (the parts and items exist, the item
sits where the finding says, the quote is in the buyer's documents); an entry that fails is dropped and listed, never repaired.
Then the repair agent gets up to REPAIR_TURNS turns to settle the open findings with the tools (`edits.py`). After the last turn
every question is checked again (`revalidate_questions`): a question one of whose changes no longer applies is not asked.

The customer's instructions carried from the outline this one is made again from are handed back to the agent after that, one at a
time in the order given (`apply_again`): each is an open finding of check I with their words and what it did then, which the agent
applies again with the tools or leaves with the reason; its state follows (`instructions.settle_again`). So the outline's own
repair never undoes what the customer asked, and a newer instruction has the last word over an older one. With no instruction and
no open finding of check I, every message is as it was before instructions existed.
"""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field

from ..domain.records import Rec, as_list, items, rec_of, recs, strs, sub, text
from ..domain.types import Json
from ..matrix.model import WHOLE
from .asking import Asker
from .building import show_findings, show_fix
from .draft import FINDING_LINES, REPAIR_TURNS, Draft, cell, fid
from .edits import apply, option_fault
from .findings import add_model_findings, open_findings, refresh
from .instructions import (WHAT_AGAIN, finding_words, instruction_finding, leave_for_content_outline, leave_for_customer, settle_again, standing,
                           writing_only)
from .gather import one_line
from .shaping import labels_of, rows_lines
from .texts import P_REPAIR, P_REVIEW, REPAIR, REVIEW_ALL, REVIEW_PART

REVIEW_AT_ONCE = 6  # part reviews asked at the same time
PARTS_HEAD = ("THE PARTS, in order (key | title | kind | buyer's or proposed | what it is for | items answered here in full | "
              "items also mentioned here | returned as | the buyer's words)")
CHANGE_FIELDS = ("turn", "tool", "finding", "reason", "did", "buyer_words", "found_in")
ITEM_KINDS = ("requirement", "gate")  # what ALL ITEMS lists


# ---- what the agent and the reviewers are shown
def message(draft: Draft, turn: int, last: list[str]) -> str:
    """The repair turn's message: the parts, the open findings, the items they name, the headings, and the results of the last turn."""
    L = [f"TURN {turn} OF {REPAIR_TURNS}", "", PARTS_HEAD]
    L += parts_lines(draft)
    L += groups_lines(draft) + files_lines(draft)
    op = open_findings(draft)
    L += ["", "OPEN FINDINGS (id | check | what | parts | items | what it rests on)"]
    L += [f"{f['id']} | {f['check']} | {cell(f['what'])} | {', '.join(strs(f, 'parts')) or 'none'} | {', '.join(strs(f, 'labels')) or 'none'} | "
          f"{cell(f['evidence']) or 'none'}" for f in op] or ["(none)"]
    L += words_lines(op) + named_lines(draft, op) + all_items_lines(draft, op)
    L += ["", "HEADINGS OF THE BUYER'S DOCUMENTS (ref | title)"] + [f"{r} | {cell(h.get('title'))}" for r, h in draft.heading_of.items()]
    L += ["", "RESULTS OF YOUR LAST TURN"] + (last or ["(none: this is your first turn)"])
    L += ["", "SETTLED FINDINGS (id | state)"]
    L += [f"{f['id']} | {f['state']}" for f in draft.findings.values() if f["state"] != "open"] or ["(none)"]
    return "\n".join(L)


def parts_lines(draft: Draft) -> list[str]:
    """One line a part: what it is for, how many items are answered in it in full and how many only mentioned."""
    out: list[str] = []
    for p in draft.parts:
        k = text(p, "key")
        held = [lab for lab in draft.at(k) if not draft.is_criterion(lab)]
        main = sum(1 for lab in held if draft.main(lab) == k)
        out.append(" | ".join([k, cell(p.get("title")), text(p, "kind"), "proposed" if p.get("proposed") else "buyer's",
                               cell(p.get("purpose") or "none"), str(main), str(len(held) - main),
                               cell("; ".join(draft.returned_names(k)) or "none"), cell(p.get("buyer_words") or "none")]))
    return out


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


def words_lines(op: list[Rec]) -> list[str]:
    """The customer's words of the open findings that carry them: an answer to a question (`answer.py`) or an instruction (check
    I); nothing when none does."""
    L: list[str] = []
    for f in op:
        a = sub(f, "answer")
        if f.get("check") == "I" and "earlier" in f:
            L.append(f"{f['id']} | an instruction to change the outline, given on an earlier outline (what it did then, in that outline's "
                     f"keys: {cell('; '.join(strs(f, 'earlier')) or 'nothing')}) | {cell(finding_words(f))}")
        elif f.get("check") == "I":
            L.append(f"{f['id']} | an instruction to change the outline | {cell(finding_words(f))}")
        elif a:
            shown = "; ".join(f"{text(o, 'key')} {text(o, 'text')}" for o in recs(a, "options"))
            L.append(f'{f["id"]} | their answer to the question "{cell(a.get("question"))}" (what was found: {cell(a.get("found") or "none")}; '
                     f"the options shown: {cell(shown)}) | {cell(a.get('text'))}")
    return ["", "THE CUSTOMER'S WORDS (finding | what they are about | their words)", *L] if L else []


def all_items_lines(draft: Draft, op: list[Rec]) -> list[str]:
    """Every requirement and pass/fail condition, while an instruction of the customer is open: it may name any of them. An R item
    whose pass/fail twin is placed is shown on its twin's line."""
    if not any(f.get("check") == "I" for f in op):
        return []
    L = ["", "ALL ITEMS (label | every place it sits now | the heading it comes from | text)"]
    for lab, info in draft.items_info.items():
        kind, twin = text(info, "kind"), text(info, "twin")
        if kind not in ITEM_KINDS or (kind == "requirement" and twin in draft.items_info):
            continue
        name = f"{lab} also {twin}" if kind == "gate" and twin else lab
        L.append(f"{name} | {cell(draft.where_text(lab))} | {cell(info.get('heading') or 'heading not known')} | {cell(info.get('text', ''))[:200]}")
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
    L = ["THE PART", " | ".join([k, cell(p.get("title")), text(p, "kind"), "proposed" if p.get("proposed") else "buyer's"])]
    L += [f"WHAT IT IS FOR: {cell(p.get('purpose'))}"] if p.get("purpose") else []
    L += [f"RETURNED AS: {'; '.join(draft.returned_names(k)) or 'none'}", f"THE BUYER'S WORDS FOR IT: {cell(p.get('buyer_words') or 'none')}"]
    rows = draft.rows().get(k)
    if rows:
        L += [f"ROWS OF ITS FORM ({', '.join(rows.refs)}, {len(rows.rows)} rows):", *rows_lines(rows, "  ")]
    L += ["", "ITEMS PLACED IN IT (label | kind | the heading it comes from | text | compliance matrix says | sits now at)"]
    for lab in draft.at(k):
        info = draft.items_info.get(lab, {})
        if draft.is_criterion(lab):
            continue  # the reviewer is not shown evaluation statements as items: the item tools do not move them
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
    dropped = await review(asker, draft)
    refresh(draft)
    found = len(open_findings(draft))
    asker.say(f"Found {found} thing{'s' if found != 1 else ''} to fix" if found else "Found nothing to fix")
    show_findings(asker, draft)
    turns = await repair_turns(asker, draft)
    turns += await apply_again(asker, draft)
    revalidate_questions(draft)
    show_findings(asker, draft)
    say_settled(asker, draft)
    return report(draft, before, dropped, turns=turns)


def say_settled(asker: Asker, draft: Draft) -> None:
    """How the findings ended, in numbers: settled (fixed or left as they are), asked as questions, and the rest."""
    n = Counter(text(f, "state") for f in draft.findings.values())
    total = sum(n.values())
    if not total:
        return
    line = f"Settled {n['fixed'] + n['left']} of {total}"
    if draft.questions:
        line += f"; {len(draft.questions)} left as questions for you"
    rest = total - n["fixed"] - n["left"] - n["asked"]
    if rest:
        line += f"; {rest} not settled"
    asker.say(line)


async def apply_again(asker: Asker, draft: Draft) -> int:
    """The customer's instructions carried in, not withdrawn, handed back to the agent one at a time in the order given, once the
    outline's own findings are settled: each is an open finding of check I (its id, their words, what it did then: `earlier`) that
    the agent applies again with the tools, or ends with `done` when it already holds, or leaves with no_change and the reason. Its
    state follows from how the finding ended. Returns the turns used."""
    turns = 0
    for instr in standing(draft.instructions):
        if writing_only(instr):  # how to write a section: the content outline's, kept and not applied
            leave_for_content_outline(instr)
            continue
        iid = text(instr, "id")
        draft.findings[iid] = {**instruction_finding(iid, text(instr, "words"), draft, what=WHAT_AGAIN), "again": True,
                               "earlier": as_list(strs(instr, "did"))}
        since = len(draft.changes)
        turns += await repair_turns(asker, draft, step=f"4b-again-{iid}", saying=f"Applying your instruction {iid} again")
        settle_again(draft, instr, since=since)
    return turns


def open_ids(draft: Draft) -> list[str]:
    return [text(f, "id") for f in open_findings(draft)]


def revalidate_questions(draft: Draft) -> None:
    """Every option of every question is tried again on the draft as it is now. A question one of whose changes no longer applies is
    not asked: it leaves the questions, and its finding is "not settled" with the reason. What a change that still applies does is
    brought up to date."""
    for q in list(draft.questions):
        f = draft.findings[text(q, "finding")]
        options = recs(q, "options")
        faults = [(i, option_fault(draft, f, o.get("change"), why=text(o, "text"))) for i, o in enumerate(options, 1)]
        bad = [(i, why) for i, (_, why) in faults if why]
        if bad:
            draft.questions.remove(q)
            f["state"], f["reason"] = "not settled", f"its question no longer applies after later changes: option {bad[0][0]}: {bad[0][1]}"
            continue
        for o, (_, (did, _)) in zip(options, faults):
            o["did"] = did


async def repair_turns(asker: Asker, draft: Draft, *, step: str = "4b-repair", purpose: str = P_REPAIR,
                       saying: str = "Fixing what the check found", first: Sequence[str] = (), turns_left: int = REPAIR_TURNS) -> int:
    """The turns of the agent: it sees the findings and the results of its last turn, and answers with calls. Returns the turns used.
    The step, the purpose of the calls and the progress line are the run's own; the application of an answer (`answer.py`) gives its own.
    `first`: what its first turn is told as the results of its last (code-built, for a second go); `turns_left`: the most turns it takes.
    Each change applied is said and shown as it is made (`building.show_fix`), and each finding as its state changes."""
    last: list[str] = list(first)
    turns = 0
    for turn in range(1, turns_left + 1):
        show_findings(asker, draft)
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
        since = len(draft.changes)
        last, edited = run_calls(asker, draft, calls, turn=turn)
        if edited:
            was = open_ids(draft)
            refresh(draft)
            leave_for_customer(draft, was, since=since)
        give_up(draft, turn)
    show_findings(asker, draft)
    return turns


def give_up(draft: Draft, turn: int) -> None:
    """A finding that calls named in two turns running and that is still open is "not settled": the loop goes on with the rest. A
    turn in which the agent is putting a refused question right (`correcting_ask`), or carrying out an instruction of the customer
    with changes applied (`progressing`), does not count."""
    for f in open_findings(draft):
        turns = draft.named_in.get(text(f, "id"), [])
        if turn in turns and turn - 1 in turns and not correcting_ask(draft, text(f, "id"), turn) and not progressing(draft, text(f, "id"), turn):
            f["state"], f["reason"] = "not settled", "named by a call in two turns running and still open"


def progressing(draft: Draft, finding: str, turn: int) -> bool:
    """Whether the finding is an instruction of the customer with a change applied for it in this turn."""
    return draft.findings[finding].get("check") == "I" and any(c.get("turn") == turn and c.get("finding") == finding for c in draft.changes)


def correcting_ask(draft: Draft, finding: str, turn: int) -> bool:
    """Whether every call that named the finding in this turn was an ask_customer refused for a fault not refused in the turn before.
    The customer can only be asked once a question passes every check, so a question refused for a new fault each turn is being put
    right, not repeated; it keeps its turns while they last (REPAIR_TURNS). A call applied, another tool refused, or the same refusal
    again counts as before."""
    def mine(r: Rec, t: int) -> bool:
        return r.get("turn") == t and rec_of(r.get("call")).get("finding") == finding

    now = [r for r in draft.refusals if mine(r, turn)]
    before = {text(r, "message") for r in draft.refusals if mine(r, turn - 1)}
    applied = any(c.get("turn") == turn and c.get("finding") == finding for c in draft.changes)
    return bool(now) and not applied and all(rec_of(r.get("call")).get("tool") == "ask_customer" and text(r, "message") not in before
                                             for r in now)


def run_calls(asker: Asker, draft: Draft, calls: list[Json], *, turn: int) -> tuple[list[str], bool]:
    """Apply the calls of one turn in order, each change said and shown as it is applied. Returns what to tell the agent about each,
    and whether anything changed."""
    last: list[str] = []
    edited = False
    for n, call in enumerate(calls, 1):
        kind, result = apply(draft, call, turn)
        tool = call.get("tool") if isinstance(call, dict) else "?"
        if kind == "applied":
            edited = True
            last.append(f"call {n} {tool} applied: {result}")
            show_fix(asker, draft, result)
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
