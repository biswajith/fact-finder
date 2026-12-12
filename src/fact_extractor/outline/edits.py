"""The tools that change the draft. Each is strict: it does the change or refuses with a message that says what was wrong and what to
send instead (`Refuse`); nothing is cut or repaired. `apply` runs one call from the repair agent.

Three guarantees are code, not wording: nothing leaves a part without the buyer's exact words or the customer's instruction, nothing is moved into a file whose
content nobody was given, and after every change the outline is whole (`Draft.check_invariants`), every placed requirement and
pass/fail condition with exactly one main place among its places. The tools carry the main place: a part merged, removed or made a
file hands it on, `move_items` from the main place moves it, `add_place` only mentions unless given the buyer's words for a new main
place, and `remove_place` never takes it.

`ask_customer` asks a full question whose every option names the one change choosing it makes; each change is tried on a copy of
the draft when the question is asked (`option_fault`), and again after the last repair turn (`repair.revalidate_questions`).

A call on a finding that carries the customer's words (an instruction, or a question answered) may rest on their words instead of
the buyer's (`authority`); its change entry names what it is about (`named`), so that a finding it opens is left for the customer
(`instructions.leave_for_customer`).
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable

from ..domain.records import Rec, as_list, number, recs, strs, text
from ..domain.types import Json
from ..matrix.model import WHOLE
from .draft import ACTS_ON, EDIT_TOOLS, READ_LINES, TOOL_FIELDS, WORDS_TOOLS, Draft, Refuse, cell, swap_place
from .gather import one_line
from .instructions import finding_words, guided_name, named
from .prescribed import FILE_KINDS, PART_KINDS
from .shaping import labels_of

EVIDENCE = ("buyer_words", "found_in", "customer_words")  # what a call rested on, as its change entry keeps it
CHANGED = EDIT_TOOLS  # the calls that carry out an instruction of the customer

Tool = Callable[[Draft, Rec], str]


# ---- one call
def apply(draft: Draft, call: Json, turn: int) -> tuple[str, str]:
    """Returns ("applied", did) | ("read", text) | ("refused", message). Never repairs a call."""
    note_named(draft, call, turn)
    try:
        rec = check_call(draft, call)
        tool = text(rec, "tool")
        draft.evidence = None
        did, entry = run_tool(draft, rec)
    except Refuse as e:
        draft.refusals.append({"turn": turn, "call": call, "message": str(e)})
        return "refused", str(e)
    if tool == "read_section":
        return "read", did
    draft.check_invariants()
    ev: Rec = draft.evidence or {}
    draft.changes.append({"turn": turn, "tool": tool, "finding": rec["finding"], "reason": text(rec, "reason").strip(), "did": did,
                          **{k: ev[k] for k in EVIDENCE if k in ev}, **entry})
    return "applied", did


def run_tool(draft: Draft, rec: Rec) -> tuple[str, Rec]:
    """Run a checked call: (what it did, what its change entry adds): for a change on a customer finding, what it is about
    (`named`)."""
    tool = text(rec, "tool")
    keys = draft.keys()
    did = TOOLS[tool](draft, rec)
    return did, {"named": named(rec, keys, draft)} if tool in EDIT_TOOLS and draft.is_customer(text(rec, "finding")) else {}


def note_named(draft: Draft, call: Json, turn: int) -> None:
    """Keep the turns a finding was named by a call in, applied or refused: the loop gives up on one named in two turns running."""
    f = call.get("finding") if isinstance(call, dict) else None
    if isinstance(f, str) and f in draft.findings:
        turns = draft.named_in.setdefault(f, [])
        if turn not in turns:
            turns.append(turn)


def check_call(draft: Draft, call: Json) -> Rec:
    """The call as an object, when it names a tool, has exactly the fields of the tool and acts on an open finding; else a refusal."""
    if not isinstance(call, dict):
        raise Refuse('a call must be an object like {"tool": "no_change", "finding": "<id>", "reason": "..."}')
    tool = call.get("tool")
    if not isinstance(tool, str) or tool not in TOOL_FIELDS:
        raise Refuse(f"{tool!r} is not a tool. The tools are: {', '.join(TOOL_FIELDS)}")
    check_fields(tool, call)
    if tool != "read_section":
        check_finding(draft, tool, call)
    return call


def check_fields(tool: str, call: Rec) -> None:
    """Every field the tool needs is there, and no other."""
    req, opt = TOOL_FIELDS[tool]
    read = tool == "read_section"
    allowed = {"tool", "finding", "reason", *req, *opt}
    need = [f for f in (() if read else ("finding", "reason")) + req if f not in call and not (f == "buyer_words" and tool in WORDS_TOOLS)]
    if need:
        raise Refuse(f"{tool}: missing {', '.join(need)}. Send {shape(tool)}")
    extra = [k for k in call if k not in allowed]
    if extra:
        raise Refuse(f"{tool}: {', '.join(extra)} is not a field of this tool. Send {shape(tool)}")


def check_finding(draft: Draft, tool: str, call: Rec) -> None:
    """The reason is a sentence and the finding is one the agent was given, still open."""
    reason, finding = call["reason"], call["finding"]
    if not isinstance(reason, str) or not reason.strip():
        raise Refuse(f"{tool}: reason is empty. Say in a sentence why this settles the finding")
    f = draft.findings.get(finding) if isinstance(finding, str) else None
    if f is None:
        raise Refuse(f"{tool}: {finding!r} is not a finding id you were given. Open findings: {open_ids(draft)}")
    if f["state"] != "open":
        raise Refuse(f"{tool}: finding {f['id']} is already {f['state']}, so it cannot be acted on. Open findings: {open_ids(draft)}")


def open_ids(draft: Draft) -> str:
    return ", ".join(text(x, "id") for x in draft.findings.values() if x["state"] == "open") or "none"


def shape(tool: str) -> str:
    """The call of a tool as the refusal shows it."""
    req, opt = TOOL_FIELDS[tool]
    head = ['"tool": "%s"' % tool] + ([] if tool == "read_section" else ['"finding": "<id of an open finding>"', '"reason": "<why>"'])
    return "{" + ", ".join(head + [f'"{f}": ...' for f in req] + [f'optional "{f}": ...' for f in opt]) + "}"


# ---- what the tools share
def need_text(tool: str, call: Rec, *fields: str) -> None:
    for f in fields:
        v = call[f]
        if not isinstance(v, str) or not v.strip():
            raise Refuse(f"{tool}: {f} must be a non-empty text")


def need_part(draft: Draft, tool: str, call: Rec, *, field: str, why: str = "") -> Rec:
    k = call[field]
    p = draft.part(k) if isinstance(k, str) else None
    if p is None:
        raise Refuse(f"{tool}: {field} {k!r} is not a part{why}. Parts now: {', '.join(draft.keys())}")
    return p


def listed(labels: list[str], n: int) -> str:
    """The first n labels, and ", ..." when there are more."""
    return ", ".join(labels[:n]) + (", ..." if len(labels) > n else "")


def plural(n: int) -> str:
    return "item" if n == 1 else "items"


def set_places(draft: Draft, lab: str, new: list[str], *, main: str) -> None:
    """Place an item at `new`, with `main` its main place ("" for an evaluation statement)."""
    draft.placements[lab]["places"] = as_list(new)
    draft.placements[lab]["main"] = main


def swap_main(draft: Draft, lab: str, *, old: str, new: str) -> str:
    """The main place of an item after the place `old` became `new`."""
    m = draft.main(lab)
    return new if m and m == old else m


def move_place(draft: Draft, lab: str, *, old: str, new: str) -> None:
    """The item's place `old` becomes `new` (each place once), and so does its main place when it was `old`."""
    set_places(draft, lab, swap_place(draft.places(lab), old, new), main=swap_main(draft, lab, old=old, new=new))


def drop_part(draft: Draft, k: str) -> None:
    draft.parts = [p for p in draft.parts if p.get("key") != k]
    for g in draft.groups:
        g["parts"] = as_list(x for x in labels_of(g.get("parts")) if x != k)


def labels_ok(tool: str, labels: Json) -> list[str]:
    """The labels as a list of texts, each once; else a refusal."""
    if not isinstance(labels, list) or not labels or any(not isinstance(x, str) for x in labels):
        raise Refuse(f'{tool}: labels must be a non-empty list of item labels, for example ["R12", "R13"]')
    names = [x for x in labels if isinstance(x, str)]
    if len(set(names)) != len(names):
        raise Refuse(f"{tool}: a label is repeated in labels ({', '.join(x for x, n in Counter(names).items() if n > 1)}). Name each item once")
    return names


def check_not_criteria(draft: Draft, tool: str, labels: list[str]) -> None:
    """An evaluation statement (C item) is placed by the placing step: the item tools do not move it."""
    for x in labels:
        if text(draft.items_info.get(x, {}), "kind") == "criterion":
            raise Refuse(f"{tool}: {x} is an evaluation statement; the placing step decides which parts it scores, and the item "
                         "tools do not move it. Settle the finding another way.")


def check_unknown(draft: Draft, tool: str, labels: list[str]) -> None:
    unknown = [x for x in labels if x not in draft.placements]
    if unknown:
        raise Refuse(f"{tool}: {', '.join(unknown)} is not an item that is placed anywhere. Use item labels from the findings")


def check_placed_at(draft: Draft, tool: str, labels: list[str], *, frm: str) -> None:
    """Every item sits at `frm` now."""
    notat = [x for x in labels if frm not in draft.places(x)]
    if notat:
        raise Refuse(f"{tool}: not placed at {frm}: "
                     + "; ".join(f"{x} is at {', '.join(draft.places(x)) or text(draft.placements[x], 'status') or 'nowhere'}" for x in notat)
                     + ". Send from as a place the item is at now")


def check_not_whole(tool: str, draft: Draft, labels: list[str], *, how: str) -> None:
    """"whole" stands alone: an item with another place cannot be sent to it."""
    multi = [x for x in labels if len(draft.places(x)) > 1]
    if multi:
        raise Refuse(f'{tool}: "whole" stands alone, but {", ".join(multi)} also sit(s) at another place. {how}')


def authority(draft: Draft, t: str, a: Rec, *, missing: str) -> Rec:
    """What a call that takes items out of a place, or moves a main place, rests on: the buyer's words, verified, when given
    ({"buyer_words", "found_in"}); else, on a finding that carries the customer's words, theirs ({"customer_words"}); else a refusal
    that says what is missing."""
    q = a.get("buyer_words")
    if isinstance(q, str) and q.strip():
        ok, ref = draft.find_quote(q)
        if not ok:
            raise Refuse(f"{t}: {ref}")
        return {"buyer_words": q.strip(), "found_in": ref}
    f = draft.findings.get(text(a, "finding"), {})
    if draft.is_customer(text(a, "finding")) and finding_words(f):
        return {"customer_words": finding_words(f)}
    raise Refuse(f"{t}: {missing}")


def rested_on(ev: Rec) -> str:
    """What a change rested on, as its reply says it."""
    if "buyer_words" in ev:
        return f"the buyer's words: \"{ev['buyer_words']}\""
    return f"the customer's words: \"{one_line(text(ev, 'customer_words'))[:80]}\""


# ---- parts
def merge_parts(draft: Draft, a: Rec) -> str:
    keep = need_part(draft, "merge_parts", a, field="keep")
    drop = need_part(draft, "merge_parts", a, field="drop")
    if keep is drop:
        raise Refuse("merge_parts: keep and drop are the same part. Send two different part keys")
    check_same_group(draft, keep, drop)
    kk, dk = text(keep, "key"), text(drop, "key")
    keep["from"] = as_list(dict.fromkeys(labels_of(keep.get("from")) + labels_of(drop.get("from"))))
    n = 0
    for lab in draft.at(dk):
        move_place(draft, lab, old=dk, new=kk)
        n += 1
    for q in draft.returned_files():
        if dk in labels_of(q.get("parts")):
            q["parts"] = as_list(swap_place(labels_of(q["parts"]), dk, kk))
    note = merge_words_and_status(keep, drop, kk)
    drop_part(draft, dk)
    draft.gone[dk] = kk
    return f"Merged {draft.name(dk)} into {draft.name(kk)}; {n} item(s) now placed at {kk}{note}"


def check_same_group(draft: Draft, keep: Rec, drop: Rec) -> None:
    gk, gd = draft.group_of(text(keep, "key")), draft.group_of(text(drop, "key"))
    if draft.group_key_of(text(keep, "key")) != draft.group_key_of(text(drop, "key")):
        raise Refuse(f"merge_parts: {draft.name(keep['key'])} is in {gk['title'] if gk else 'no group'} and {draft.name(drop['key'])} is in "
                     f"{gd['title'] if gd else 'no group'}. Only parts of the same group can be merged; settle the finding another way")


def merge_words_and_status(keep: Rec, drop: Rec, kk: str) -> str:
    """The dropped part's buyer's words join the kept part's; the kept part is proposed only when both were. Returns the note."""
    if drop.get("buyer_words") and drop["buyer_words"] != keep.get("buyer_words"):
        keep["buyer_words"] = " / ".join(x for x in (text(keep, "buyer_words"), text(drop, "buyer_words")) if x)
    if keep.get("proposed") and not drop.get("proposed"):
        keep["proposed"] = False
        return f"; {kk} is now the buyer's part"
    keep["proposed"] = bool(keep.get("proposed") and drop.get("proposed"))
    return ""


def move_part(draft: Draft, a: Rec) -> str:
    p = need_part(draft, "move_part", a, field="part")
    k = text(p, "key")
    after = a["after"]
    if not isinstance(after, str) or (after != "start" and (not draft.part(after) or after == k)):
        raise Refuse(f"move_part: after {after!r} must be another part key or \"start\". Parts now: {', '.join(draft.keys())}")
    check_move_group(draft, k, after)
    if after == "start":
        move_to_start(draft, p)
    else:
        move_after(draft, p, after)
    for g in draft.groups:
        g["parts"] = as_list(x for x in draft.keys() if x in labels_of(g.get("parts")))
    return f"Moved {draft.name(k)} to {'the start' if after == 'start' else 'right after ' + draft.name(after)}"


def check_move_group(draft: Draft, k: str, after: str) -> None:
    """A move may not put a part into or out of a group."""
    gp = draft.group_of(k)
    if after != "start" and draft.group_key_of(after) != draft.group_key_of(k):
        ga = draft.group_of(after)
        raise Refuse(f"move_part: {draft.name(k)} is in {gp['title'] if gp else 'no group'} and {draft.name(after)} is in "
                     f"{ga['title'] if ga else 'no group'}; a move may not put a part into or out of a group. Name a part of the same group")


def move_to_start(draft: Draft, p: Rec) -> None:
    k = text(p, "key")
    seq = draft.seq_of(k)
    mates = [text(q, "key") for q in seq if q is not p]
    if not mates:
        raise Refuse(f"move_part: {draft.name(k)} has no other part to move before")
    if seq[0] is p:
        raise Refuse(f"move_part: {draft.name(k)} is already first")
    draft.parts.remove(p)
    draft.parts.insert(draft.keys().index(mates[0]), p)


def move_after(draft: Draft, p: Rec, after: str) -> None:
    k = text(p, "key")
    order = draft.keys()
    i = order.index(k)
    if i > 0 and order[i - 1] == after:
        raise Refuse(f"move_part: {draft.name(k)} is already right after {draft.name(after)}")
    draft.parts.remove(p)
    draft.parts.insert(draft.keys().index(after) + 1, p)


def add_part(draft: Draft, a: Rec) -> str:
    after = check_add_part(draft, a)
    title, kind = text(a, "title"), a["kind"]
    draft.max_key += 1
    p: Rec = {"key": f"S{draft.max_key}", "title": title.strip(), "kind": kind, "proposed": True, "from": [], "limit": "", "cite": [],
              "note": "", "buyer_words": ""}
    i = 0 if after == "start" else len(draft.parts) if after == "end" else draft.keys().index(after) + 1
    draft.parts.insert(i, p)
    where = "at the start" if after == "start" else "at the end" if after == "end" else "after " + draft.name(after)
    return f"Added the proposed {kind} {draft.name(p['key'])} {where}"


def check_add_part(draft: Draft, a: Rec) -> str:
    """The new part has a new title and a kind, and goes at the start, the end or after a part that is in no group. Returns "after"."""
    t = "add_part"
    need_text(t, a, "title")
    kind, after = a["kind"], a["after"]
    if text(a, "title").strip().lower() in (text(p, "title").strip().lower() for p in draft.parts):
        raise Refuse(f"{t}: a part titled {a['title']!r} already exists. Use another title, or settle the finding another way")
    if kind not in PART_KINDS:
        raise Refuse(f"{t}: kind {kind!r} is not one of {', '.join(PART_KINDS)}")
    if not isinstance(after, str) or (after not in ("start", "end") and not draft.part(after)):
        raise Refuse(f"{t}: after {after!r} must be a part key, \"start\" or \"end\". Parts now: {', '.join(draft.keys())}")
    if after not in ("start", "end") and draft.group_of(after):
        raise Refuse(f"{t}: {draft.name(after)} is inside a group, and a new part cannot be put into a group. "
                     "Use \"end\" or a part that is in no group")
    return after


def rename_part(draft: Draft, a: Rec) -> str:
    """A part gets the title the writer wants. A buyer's part keeps the buyer's title as `buyer_title`, set on its first rename and never
    overwritten; the buyer's wording is read from there (`Draft.buyer_name`)."""
    t = "rename_part"
    p = need_part(draft, t, a, field="part")
    need_text(t, a, "title")
    title = " ".join(text(a, "title").split())
    if title == text(p, "title"):
        raise Refuse(f"{t}: {draft.name(text(p, 'key'))} already has the title {title!r}; nothing was changed")
    if title.lower() in (text(q, "title").strip().lower() for q in draft.parts if q is not p):
        raise Refuse(f"{t}: a part titled {title!r} already exists. Use another title, or settle the finding another way")
    old = text(p, "title")
    if not p.get("proposed") and not p.get("buyer_title"):
        p["buyer_title"] = old
    p["title"] = title
    return f"Renamed {text(p, 'key')} from {old!r} to {title!r}" + (f" (the buyer's title: {text(p, 'buyer_title')!r})" if p.get("buyer_title") else "")


def remove_part(draft: Draft, a: Rec) -> str:
    t = "remove_part"
    p = need_part(draft, t, a, field="part")
    k = text(p, "key")
    check_removable(draft, t, p)
    placed = draft.at(k)
    to = a.get("items_to")
    if placed and to is None:
        raise Refuse(f"{t}: {len(placed)} item(s) are placed at {draft.name(k)} ({listed(placed, 8)}). "
                     'Send items_to: another part key or "whole"')
    if to is not None:
        check_items_to(draft, t, k, to=to, placed=placed)
    for lab in placed:
        if to == WHOLE:
            set_places(draft, lab, [WHOLE], main="" if draft.is_criterion(lab) else WHOLE)
        else:
            move_place(draft, lab, old=k, new=text(a, "items_to"))
    drop_part(draft, k)
    if to and to != WHOLE:
        draft.gone[k] = text(a, "items_to")
    return f"Removed the proposed part {draft.name(k)}" + (f"; {len(placed)} item(s) moved to {to}" if placed else "")


def check_removable(draft: Draft, t: str, p: Rec) -> None:
    """Only a proposed part with no prescribed item, and that no returned file is named as answering, can be removed."""
    k = text(p, "key")
    if not p.get("proposed"):
        raise Refuse(f"{t}: {draft.name(k)} is one of the buyer's parts: merge it or mark it as returned in a file instead")
    if labels_of(p.get("from")):
        raise Refuse(f"{t}: {draft.name(k)} carries the buyer's items {', '.join(strs(p, 'from'))}; merge it into another part instead")
    if any(k in labels_of(q.get("parts")) for q in draft.returned_files()):
        raise Refuse(f"{t}: a returned file is named as answering {draft.name(k)}; settle that first")


def check_items_to(draft: Draft, t: str, k: str, *, to: Json, placed: list[str]) -> None:
    """Where the items of a removed part go: another part, or "whole" when none of them has another place."""
    if not isinstance(to, str) or to == k or (to != WHOLE and not draft.part(to)):
        raise Refuse(f"{t}: items_to {to!r} must be another existing part key or \"whole\". "
                     f"Parts now: {', '.join(x for x in draft.keys() if x != k)}")
    if to == WHOLE:
        multi = [x for x in placed if len(draft.places(x)) > 1]
        if multi:
            raise Refuse(f'{t}: "whole" stands alone, but {", ".join(multi)} also sit(s) at another place. Send items_to as a part key')


def set_returned_as(draft: Draft, a: Rec) -> str:
    t = "set_returned_as"
    fp = need_part(draft, t, a, field="file_part")
    ps = check_file_part(draft, t, fp, a=a)
    k, to, name = text(fp, "key"), text(a, "items_to"), text(a, "name").strip()
    for lab in labels_of(fp.get("from")) or [""]:
        draft.returned_as.append({"label": lab, "name": name, "parts": as_list(ps), "why": text(a, "why").strip()})
    n = 0
    for lab in draft.at(k):
        move_place(draft, lab, old=k, new=to)
        n += 1
    add_words_to_parts(draft, fp, ps)
    drop_part(draft, k)
    draft.gone[k] = to
    return f"{draft.name(k)} is no longer a part: it is the file {name!r} that answers {', '.join(ps)}; {n} item(s) now at {to}"


def check_file_part(draft: Draft, t: str, fp: Rec, *, a: Rec) -> list[str]:
    """The file part is a buyer's form, attachment or table; the parts it answers exist. Returns the parts."""
    k = text(fp, "key")
    if fp.get("kind") not in FILE_KINDS:
        raise Refuse(f"{t}: {draft.name(k)} is a {fp.get('kind')}, not a form, attachment or table. "
                     "Only a file the buyer wants completed or attached can be marked as a returned file")
    if fp.get("proposed"):
        raise Refuse(f"{t}: {draft.name(k)} is a proposed part, not the buyer's: remove it with remove_part instead")
    names = answered_parts(draft, t, a["parts"], k=k)
    need_text(t, a, "name", "why")
    if not isinstance(a["items_to"], str) or a["items_to"] not in names:
        raise Refuse(f"{t}: items_to {a['items_to']!r} must be one of the parts you named ({', '.join(names)}): "
                     "it is where the items placed at the file go")
    if any(k in labels_of(q.get("parts")) for q in draft.returned_files()):
        raise Refuse(f"{t}: {draft.name(k)} is itself named as a part answered by a returned file; settle that finding first or use another tool")
    return names


def answered_parts(draft: Draft, t: str, ps: Json, *, k: str) -> list[str]:
    """The parts a file answers: other existing parts, each once."""
    if not isinstance(ps, list) or not ps or any(not isinstance(x, str) for x in ps):
        raise Refuse(f'{t}: parts must be a non-empty list of part keys, for example ["S5"]')
    names = labels_of(ps)
    bad = [x for x in names if x == k or not draft.part(x)]
    if bad or len(set(names)) != len(names):
        raise Refuse(f"{t}: parts must be other existing parts, each once; wrong: {', '.join(bad) or 'a repeat'}. "
                     f"Parts now: {', '.join(x for x in draft.keys() if x != k)}")
    return names


def add_words_to_parts(draft: Draft, fp: Rec, ps: list[str]) -> None:
    """The buyer's words for the file part are added to the buyer's words of every part it answers."""
    words = text(fp, "buyer_words")
    if not words:
        return
    for x in ps:
        q = draft.need(x)
        if words not in text(q, "buyer_words"):
            q["buyer_words"] = " / ".join(y for y in (text(q, "buyer_words"), words) if y)


# ---- items
def move_items(draft: Draft, a: Rec) -> str:
    t = "move_items"
    labels = labels_ok(t, a["labels"])
    check_not_criteria(draft, t, labels)
    frm, to = a["from"], a["to"]
    if not isinstance(frm, str) or not isinstance(to, str):
        raise Refuse('move_items: from and to must each be one place: a part key, a group key or "whole"')
    check_move_places(draft, frm, to)
    ev = authority(draft, t, a, missing="taking an item out of a part needs the buyer's words that show it does not belong there, copied exactly "
                                '("buyer_words"). To place it somewhere as well, use add_place; when the documents do not settle it, ask the customer')
    check_unknown(draft, t, labels)
    check_placed_at(draft, t, labels, frm=frm)
    if to == WHOLE:
        check_not_whole(t, draft, labels, how="Send those items to a part, or leave them out")
    for x in labels:
        if to == WHOLE:
            set_places(draft, x, [WHOLE], main=WHOLE)
        else:
            move_place(draft, x, old=frm, new=to)
        draft.moved.add(x)
    draft.n_moved += len(labels)
    draft.evidence = ev
    return f"Moved {len(labels)} item(s) ({listed(labels, 6)}) from {draft.name(frm)} to {draft.name(to)} ({rested_on(ev)})"


def check_move_places(draft: Draft, frm: str, to: str) -> None:
    """From and to are two different places of the outline, and the target is not a file that nobody was given."""
    if frm == to:
        raise Refuse("move_items: from and to are the same place. Name the place the items are at now, and the place they should go to")
    if to not in draft.targets():
        raise Refuse(f"move_items: to {to!r} is not a part, a group or \"whole\". Choose one of: {', '.join(draft.targets())}")
    if draft.part(to) and draft.returned_names(to):
        raise Refuse(f"move_items: {draft.name(to)} is returned as the file \"{'; '.join(draft.returned_names(to))}\", whose content was not given: "
                     f"items cannot be taken out of {frm} into it. Use add_place to place them there as well, or ask the customer")


def add_place(draft: Draft, a: Rec) -> str:
    t = "add_place"
    labels, to = labels_ok(t, a["labels"]), a["to"]
    check_not_criteria(draft, t, labels)
    if to == WHOLE:
        raise Refuse(f'{t}: to "whole" stands alone; use move_items to send an item to the whole response')
    if not isinstance(to, str) or to not in draft.targets():
        raise Refuse(f"{t}: to {to!r} is not a part or a group. Choose one of: {', '.join(x for x in draft.targets() if x != WHOLE)}")
    ev = main_words(draft, a, to=to)
    nowhere = sits_nowhere(draft, t, labels) if draft.is_customer(text(a, "finding")) else []
    rest = [x for x in labels if x not in nowhere]
    if rest:
        check_unknown(draft, t, rest)
        check_can_add(draft, t, rest, to=to, main=ev is not None)
    said = [place_nowhere(draft, nowhere, to=to)] if nowhere else []
    if rest:
        said.append(add_to(draft, rest, to=to, ev=ev))
    draft.evidence = ev
    return "; ".join(said)


def add_to(draft: Draft, labels: list[str], *, to: str, ev: Rec | None) -> str:
    """Mention items at `to`, or make it their main place when the call rests on words (`ev`); the caller checked them."""
    added = [x for x in labels if to not in draft.places(x)]
    for x in labels:
        set_places(draft, x, draft.places(x) + ([to] if x in added else []), main=to if ev else draft.main(x))
    draft.n_added += len(added)
    if ev is None:
        return f"Also mentioned {len(labels)} item(s) ({listed(labels, 6)}) at {draft.name(to)}"
    return (f"Made {draft.name(to)} the main place of {len(labels)} item(s) ({listed(labels, 6)}); their old main place keeps a mention "
            f"({rested_on(ev)})")


def sits_nowhere(draft: Draft, t: str, labels: list[str]) -> list[str]:
    """The items of a customer's add_place that sit nowhere now: placed nowhere, or known and not in the placements. An R item placed
    as its pass/fail twin is refused: the twin is the item that is placed."""
    out: list[str] = []
    for x in labels:
        twin = text(draft.items_info.get(x, {}), "twin")
        if x not in draft.placements and twin in draft.placements:
            raise Refuse(f"{t}: {x} is placed as its pass/fail twin {twin}; send {twin}")
        if (x in draft.placements and not draft.places(x)) or (x not in draft.placements and x in draft.items_info):
            out.append(x)
    return out


def place_nowhere(draft: Draft, labels: list[str], *, to: str) -> str:
    """The customer puts items that sat nowhere at `to`, which becomes their main place."""
    for x in labels:
        draft.placements[x] = {"places": [to], "main": to, "status": "", "reason": ""}
    draft.n_added += len(labels)
    return f"Placed {len(labels)} item(s) ({listed(labels, 6)}) at {draft.name(to)}, where they are answered in full"


def main_words(draft: Draft, a: Rec, *, to: str) -> Rec | None:
    """The verified buyer's words of an add_place that makes `to` the main place; None when it only mentions the items there."""
    t = "add_place"
    if "main" not in a:
        if "buyer_words" in a:
            raise Refuse(f"{t}: buyer_words is only for main: true")
        return None
    if a["main"] is not True:
        raise Refuse(f"{t}: main must be true, or left out")
    return authority(draft, t, a, missing=f"making {to} the main place needs the buyer's words that say the items are answered there, "
                                           'copied exactly ("buyer_words"); to mention them there only, leave main out')


def check_can_add(draft: Draft, t: str, labels: list[str], *, to: str, main: bool) -> None:
    """Each item sits somewhere now, not at "whole" (which stands alone), and not at `to` already: as its main place when `to` is to
    become it, at all when the item is only to be mentioned there."""
    nowhere = [x for x in labels if not draft.places(x)]
    if nowhere:
        raise Refuse(f"{t}: {', '.join(nowhere)} sit(s) nowhere now, so there is no place to add to. "
                     "Settle the finding another way, or ask the customer")
    if main:
        there = [x for x in labels if draft.main(x) == to]
        if there:
            raise Refuse(f"{t}: {draft.name(to)} is already the main place of {', '.join(there)}; nothing was applied. "
                         "Send only items whose main place is elsewhere")
    else:
        there = [x for x in labels if to in draft.places(x)]
        if there:
            raise Refuse(f"{t}: {', '.join(there)} already sit(s) at {draft.name(to)}; nothing was applied. Send only items that do not sit there")
    whole = [x for x in labels if WHOLE in draft.places(x)]
    if whole:
        raise Refuse(f'{t}: {", ".join(whole)} sit(s) at "whole", which stands alone, so no part can be added. Settle the finding another way')


def remove_place(draft: Draft, a: Rec) -> str:
    t = "remove_place"
    labels, frm = labels_ok(t, a["labels"]), a["from"]
    check_not_criteria(draft, t, labels)
    if not isinstance(frm, str) or frm not in draft.targets():
        raise Refuse(f'{t}: from {frm!r} is not a part, a group or "whole". Choose one of: {", ".join(draft.targets())}')
    check_unknown(draft, t, labels)
    check_placed_at(draft, t, labels, frm=frm)
    mains = [x for x in labels if draft.main(x) == frm]
    if mains:
        raise Refuse(f"{t}: {frm} is the main place of {', '.join(mains)}; move the main place with move_items and the buyer's words, or leave it")
    ev = authority(draft, t, a, missing="taking an item out of a part needs the buyer's words that show it does not belong there, copied exactly "
                                '("buyer_words"). When the documents do not settle it, ask the customer, or leave the item where it is')
    for x in labels:
        set_places(draft, x, [p for p in draft.places(x) if p != frm], main=draft.main(x))
        draft.moved.add(x)
    draft.n_removed += len(labels)
    draft.evidence = ev
    return f"Took {len(labels)} {plural(len(labels))} ({listed(labels, 6)}) out of {draft.name(frm)} ({rested_on(ev)})"


# ---- asking, leaving, reading
def ask_customer(draft: Draft, a: Rec) -> str:
    t = "ask_customer"
    f = draft.findings[text(a, "finding")]
    if f.get("answer"):
        raise Refuse(f"{t}: the customer already answered this finding: settle it by their answer with the other tools, or call no_change with the reason")
    question = check_ask_text(t, a)
    sides = check_sides(draft, t, a["buyer_words"])
    options = check_option_shapes(t, a["options"])
    dids = check_option_changes(draft, t, f, options=options)
    check_same_choice(draft, t, options=options, finding=text(f, "id"))
    if any(x["finding"] == f["id"] for x in draft.questions):
        raise Refuse(f"{t}: finding {f['id']} already has a question; one question per finding")
    reason = text(a, "reason").strip()
    f["state"], f["reason"] = "asked", reason
    draft.questions.append({"finding": f["id"], "question": question, "found": text(a, "found").strip(), "buyer_words": as_list(sides),
                            "why_open": text(a, "why_open").strip(),
                            "options": [{"key": str(i), "text": text(o, "text").strip(), "change": o["change"], "did": did}
                                        for i, (o, did) in enumerate(zip(options, dids), 1)],
                            "reason": reason})
    return f"Asked the customer: {question} Options: " + "; ".join(f"{i} {text(o, 'text').strip()}" for i, o in enumerate(options, 1))


def check_ask_text(t: str, a: Rec) -> str:
    """The question, what was found and why the documents do not settle it. Returns the question."""
    question = check_question(t, a["question"])
    for name in ("found", "why_open"):
        v = a[name]
        if not isinstance(v, str) or not v.strip():
            raise Refuse(f"{t}: {name} must be a non-empty text")
        if not 10 <= len(v.strip()) <= 400:
            raise Refuse(f"{t}: {name}: it is {len(v.strip())} characters; give 10 to 400")
    return question


def check_sides(draft: Draft, t: str, words: Json) -> list[Rec]:
    """The buyer's words on each side: 1 to 4 exact quotes, each found in the buyer's documents. Returns [{"words", "found_in"}]."""
    if not isinstance(words, list) or not 1 <= len(words) <= 4 or any(not isinstance(w, str) for w in words):
        raise Refuse(f"{t}: buyer_words must be a list of 1 to 4 exact quotes from the buyer's documents, the words on each side")
    out: list[Rec] = []
    for n, w in enumerate(words, 1):
        ok, ref = draft.find_quote(w)
        if not ok:
            raise Refuse(f"{t}: buyer_words {n}: {ref}")
        out.append({"words": str(w).strip(), "found_in": ref})
    return out


def check_option_shapes(t: str, opts: Json) -> list[Rec]:
    """2 to 4 options, each exactly a text and a change (a call, or null); at most one null; no two the same change."""
    objs = [o for o in opts if isinstance(o, dict)] if isinstance(opts, list) else []
    if not isinstance(opts, list) or len(objs) != len(opts) or not 2 <= len(objs) <= 4:
        raise Refuse(f'{t}: options must be 2 to 4 objects {{"text": ..., "change": a tool call or null}}; got {len(objs)}')
    for i, o in enumerate(objs, 1):
        if set(o) != {"text", "change"}:
            raise Refuse(f"{t}: option {i}: fields are text and change, nothing else")
        n = len(o["text"].strip()) if isinstance(o["text"], str) else 0
        if not 10 <= n <= 200:
            raise Refuse(f"{t}: option {i}: text is {n} characters; give 10 to 200 saying what choosing it means")
    check_distinct(t, objs)
    return objs


def check_distinct(t: str, objs: list[Rec]) -> None:
    """At most one option keeps the outline as it is, and no two make the same change."""
    nulls = sum(1 for o in objs if o["change"] is None)
    if nulls > 1:
        raise Refuse(f"{t}: options: at most one option keeps the outline as it is (change null); {nulls} do")
    seen: dict[str, int] = {}
    for i, o in enumerate(objs, 1):
        c = canonical(o["change"])
        if o["change"] is not None and c in seen:
            raise Refuse(f"{t}: options {seen[c]} and {i} make the same change; every option must differ")
        seen.setdefault(c, i)


def canonical(change: Json) -> str:
    """A change as canonical JSON: two changes are the same when these are."""
    return json.dumps(change, sort_keys=True, ensure_ascii=False)


def check_option_changes(draft: Draft, t: str, f: Rec, *, options: list[Rec]) -> list[str]:
    """Each option's change acts on the finding, applies to a copy of the draft and changes it. Returns what each did ("" for null)."""
    dids: list[str] = []
    for i, o in enumerate(options, 1):
        did, fault = option_fault(draft, f, o["change"], why=text(o, "text").strip())
        if fault:
            raise Refuse(f"{t}: option {i}: {fault}")
        dids.append(did)
    return dids


def option_fault(draft: Draft, f: Rec, change: Json, *, why: str) -> tuple[str, str]:
    """Try one option's change on a copy of the draft, with the finding open there and the option's text `why` as the reason:
    (what it did, "") or ("", why it does not apply). A null change keeps the outline as it is: ("", "")."""
    if change is None:
        return "", ""
    tool = change.get("tool") if isinstance(change, dict) else change
    if not isinstance(change, dict) or not isinstance(tool, str) or tool not in EDIT_TOOLS:
        return "", (f"change: {tool!r} is not an edit tool; use one of {', '.join(EDIT_TOOLS)}, or null to keep the outline as it is")
    if "finding" in change or "reason" in change:
        return "", "change must not carry finding or reason: they are this question's"
    about = strs(f, "parts") + strs(f, "labels")
    if not any(v in about for k in ACTS_ON for v in [text(change, k), *strs(change, k)] if v):
        return "", (f"change acts on none of the parts or items of finding {f['id']} ({', '.join(about) or 'none'}); "
                    "a choice must settle this finding")
    d2 = draft.trial()
    d2.findings[text(f, "id")]["state"] = "open"
    try:
        rec = check_call(d2, {**change, "finding": text(f, "id"), "reason": why})
        did = TOOLS[tool](d2, rec)
    except Refuse as e:
        return "", f"its change would be refused: {e}"
    d2.check_invariants()
    if d2.snapshot() == draft.snapshot():
        return "", "its change leaves the outline as it is; use change null for that option"
    return did, ""


def check_same_choice(draft: Draft, t: str, *, options: list[Rec], finding: str) -> None:
    """A choice is asked once: another finding whose options make the same changes waits on the same answer."""
    mine = {canonical(o["change"]) for o in options if o["change"] is not None}
    for x in draft.questions:
        theirs = {canonical(o.get("change")) for o in recs(x, "options") if o.get("change") is not None}
        if x["finding"] != finding and theirs == mine:
            raise Refuse(f"{t}: the customer is already asked the same choice (finding {x['finding']}); one question per choice. "
                         "This finding waits on the same answer: call no_change for it with that as the reason.")


def check_question(t: str, q: Json) -> str:
    """One short question that ends in "?" and has no marker in it."""
    if not isinstance(q, str) or q != q.strip():
        raise Refuse(f"{t}: question: must be text with no space at the start or end; send the question alone")
    if not 10 <= len(q) <= 200:
        raise Refuse(f"{t}: question: it is {len(q)} characters; give 10 to 200, one short question")
    if not q.endswith("?"):
        raise Refuse(f'{t}: question: must end with "?"; ask one question the buttons answer, for example "Which part answers this?"')
    if "[[" in q:
        raise Refuse(f"{t}: question: must not contain a [[ marker; write plain words, the card shows the options")
    return q


def set_guidance(draft: Draft, a: Rec) -> str:
    # Kept for the content-outline tool; the proposal outline does not call it (docs/outline-proposal-only-spec.md). It is not a repair tool (not in `TOOLS` or `draft.TOOL_FIELDS`).
    """The customer's words become guidance for the plan of a part, of every part of a group, or of every part."""
    t, fid = "set_guidance", text(a, "finding")
    if text(draft.findings[fid], "check") != "I":
        raise Refuse(f"{t}: only for a finding of check I (an instruction of the customer): the customer's words are the guidance; "
                     "settle this finding another way")
    p = a["part"]
    if not isinstance(p, str) or p not in draft.targets():
        raise Refuse(f"{t}: part {p!r} is not a part, a group or \"whole\". Choose one of: {', '.join(draft.targets())}")
    name = guided_name(draft, p)
    if any(c.get("tool") == t and c.get("finding") == fid and c.get("guidance") == p for c in draft.changes):
        raise Refuse(f"{t}: {name} already follows instruction {fid}; nothing was applied")
    head = "Every part" if p == WHOLE else f"Every part of {name}" if p in draft.group_keys() else name
    return f"{head} will follow the customer's instruction {fid} when its plan is written"


def done(draft: Draft, a: Rec) -> str:
    """An instruction of the customer is carried out: its finding is fixed with the reason. Only after a change for it, unless it is
    one handed back on an outline made again (`again`), which may already hold; one handed back that guided a plan then
    (`guided_before`) must guide one in this outline first."""
    fid = text(a, "finding")
    f = draft.findings[fid]
    if text(f, "check") != "I":
        raise Refuse("done: only for a finding of check I (an instruction of the customer); settle this finding with the tools, or no_change")
    mine = [text(c, "tool") for c in draft.changes if c.get("finding") == fid]
    if not f.get("again") and not any(t in (*CHANGED, "set_guidance") for t in mine):  # set_guidance: kept for the content-outline tool
        raise Refuse(f"done: no change has been applied for {fid} yet; carry the instruction out with the tools first, or call no_change "
                     "with what stops it and what the customer could ask for instead")
    if strs(f, "guided_before") and "set_guidance" not in mine:  # Kept for the content-outline tool; the proposal outline does not call it (docs/outline-proposal-only-spec.md).
        raise Refuse(f"done: instruction {fid} guided the plan of {'; '.join(strs(f, 'guided_before'))} on the earlier outline and guides "
                     "nothing in this one; call set_guidance on the part, group or \"whole\" of this outline it belongs to, then done; or "
                     "call no_change with the reason it no longer applies")
    f["state"], f["reason"] = "fixed", text(a, "reason").strip()
    return f"Carried out the customer's instruction {fid}: {text(a, 'reason').strip()}"


SETTLED = ("K5", "K6", "M1")  # findings about proposed parts the buyer's parts already hold: settled, never left


def waits_on_answer(draft: Draft, f: Rec) -> bool:
    """Whether the customer answered this finding, or is asked about another that shares a part with it (the same choice is asked once)."""
    return bool(f.get("answer")) or any(set(strs(draft.findings[x["finding"]], "parts")) & set(strs(f, "parts"))
                                        for x in draft.questions if x["finding"] != f["id"] and x["finding"] in draft.findings)


def check_not_left(draft: Draft, f: Rec) -> None:
    """K5, K6 and M1 between proposed parts are not left as they are: merge, move into the buyer's part, or ask."""
    between_proposed = all((draft.part(k) or {}).get("proposed") for k in strs(f, "parts"))
    if f.get("check") not in SETTLED or not (between_proposed or f.get("check") == "K6") or waits_on_answer(draft, f):
        return
    raise Refuse(f"no_change: {f['id']} ({f['check']}) cannot be left as it is: proposed parts that draw on the same sections, or that the buyer's "
                 "parts already hold, are not kept apart. Merge the parts (merge_parts), move the items into the buyer's part "
                 "(move_items, or remove_part with items_to), or, when the buyer's documents truly do not settle it, ask_customer")


def no_change(draft: Draft, a: Rec) -> str:
    f = draft.findings[text(a, "finding")]
    check_not_left(draft, f)
    f["state"], f["reason"] = "left", text(a, "reason").strip()
    return f"Left {f['id']} as it is: {text(a, 'reason').strip()}"


def read_section(draft: Draft, a: Rec) -> str:
    ref = a["heading"]
    h = draft.heading_of.get(ref) if isinstance(ref, str) else None
    if not h:
        raise Refuse("read_section: not a heading ref you were given")
    lines = [u for u in draft.units_by_doc.get(number(h, "doc_no"), []) if u.get("section", "") == h.get("title")]
    out = [f"{h.get('ref')} {cell(h.get('title'))}: {min(len(lines), READ_LINES)} of {len(lines)} lines"]
    out += [f"{u.get('id')} | {cell(u.get('text'))[:600]}" for u in lines[:READ_LINES]]
    return "\n".join(out)


TOOLS: dict[str, Tool] = {
    "merge_parts": merge_parts, "move_part": move_part, "move_items": move_items, "add_place": add_place, "remove_place": remove_place,
    "set_returned_as": set_returned_as, "add_part": add_part, "remove_part": remove_part, "rename_part": rename_part, "ask_customer": ask_customer,
    "done": done, "no_change": no_change, "read_section": read_section,
}
