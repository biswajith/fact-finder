"""The tools that change the draft. Each is strict: it does the change or refuses with a message that says what was wrong and what to
send instead (`Refuse`); nothing is cut or repaired. `apply` runs one call from the repair agent.

Three guarantees are code, not wording: nothing leaves a part without the buyer's exact words, nothing is moved into a file whose
content nobody was given, and after every change the outline is whole (`Draft.check_invariants`).
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable

from ..domain.records import Rec, as_list, number, recs, strs, text
from ..domain.types import Json
from ..matrix.model import WHOLE
from .draft import (FILE_KINDS, READ_LINES, TOOL_FIELDS, WORDS_TOOLS, Draft, Refuse, cell, swap_place)
from .shaping import labels_of

PART_KINDS = ("section", "form", "attachment", "table")

Tool = Callable[[Draft, Rec], str]


# ---- one call
def apply(draft: Draft, call: Json, turn: int) -> tuple[str, str]:
    """Returns ("applied", did) | ("read", text) | ("refused", message). Never repairs a call."""
    note_named(draft, call, turn)
    try:
        rec = check_call(draft, call)
        tool = text(rec, "tool")
        draft.evidence = None
        did = TOOLS[tool](draft, rec)
    except Refuse as e:
        draft.refusals.append({"turn": turn, "call": call, "message": str(e)})
        return "refused", str(e)
    if tool == "read_section":
        return "read", did
    draft.check_invariants()
    draft.changes.append({"turn": turn, "tool": tool, "finding": rec["finding"], "reason": text(rec, "reason").strip(), "did": did,
                          **({"buyer_words": draft.evidence["buyer_words"], "found_in": draft.evidence["found_in"]} if draft.evidence else {})})
    return "applied", did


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


def criteria_of(p: Rec) -> list[Json]:
    """The list of criteria of a part (made when the part has none)."""
    v = p.get("criteria")
    if isinstance(v, list):
        return v
    made: list[Json] = []
    p["criteria"] = made
    return made


def set_places(draft: Draft, lab: str, new: list[str]) -> None:
    """Place an item at `new`. A criterion's place is also the part's list of criteria, and "whole" is the list of whole-response ones."""
    old = draft.places(lab)
    draft.placements[lab]["places"] = as_list(new)
    if not lab.startswith("C"):
        return
    for k in old:
        p = draft.part(k)
        if k not in new and p and lab in criteria_of(p):
            criteria_of(p).remove(lab)
    for k in new:
        p = draft.part(k)
        if k not in old and p and lab not in criteria_of(p):
            criteria_of(p).append(lab)
    set_whole_criteria(draft, lab, old=old, new=new)


def set_whole_criteria(draft: Draft, lab: str, *, old: list[str], new: list[str]) -> None:
    """A criterion that moves to or from "whole" joins or leaves the list of criteria of the whole response."""
    if WHOLE in old and WHOLE not in new and lab in draft.criteria_whole:
        draft.criteria_whole.remove(lab)
    if WHOLE in new and WHOLE not in old and lab not in draft.criteria_whole:
        draft.criteria_whole.append(lab)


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
    """A scoring criterion is decided for a whole part: the item tools do not move it."""
    for x in labels:
        if text(draft.items_info.get(x, {}), "kind") == "criterion":
            raise Refuse(f"{tool}: {x} is a scoring criterion; criteria are decided for a whole part and are not moved as items. "
                         "Settle the finding another way.")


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


def verified_words(draft: Draft, tool: str, a: Rec, *, missing: str) -> Rec:
    """The verified buyer's words of a call that takes items out of a place: {"buyer_words", "found_in"}."""
    q = a.get("buyer_words")
    if not isinstance(q, str) or not q.strip():
        raise Refuse(f"{tool}: {missing}")
    ok, ref = draft.find_quote(q)
    if not ok:
        raise Refuse(f"{tool}: {ref}")
    return {"buyer_words": q.strip(), "found_in": ref}


# ---- parts
def merge_parts(draft: Draft, a: Rec) -> str:
    keep = need_part(draft, "merge_parts", a, field="keep")
    drop = need_part(draft, "merge_parts", a, field="drop")
    if keep is drop:
        raise Refuse("merge_parts: keep and drop are the same part. Send two different part keys")
    check_same_group(draft, keep, drop)
    kk, dk = text(keep, "key"), text(drop, "key")
    keep["from"] = as_list(dict.fromkeys(labels_of(keep.get("from")) + labels_of(drop.get("from"))))
    keep["criteria"] = as_list(dict.fromkeys(labels_of(keep.get("criteria")) + labels_of(drop.get("criteria"))))
    n = 0
    for lab, e in draft.placements.items():
        if dk in strs(e, "places"):
            set_places(draft, lab, swap_place(strs(e, "places"), dk, kk))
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
    p: Rec = {"key": f"S{draft.max_key}", "title": title.strip(), "kind": kind, "proposed": True, "from": [], "limit": "", "criteria": [],
              "cite": [], "note": "", "buyer_words": ""}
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
        set_places(draft, lab, [WHOLE] if to == WHOLE else swap_place(draft.places(lab), k, text(a, "items_to")))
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
    for lab, e in draft.placements.items():
        if k in strs(e, "places"):
            set_places(draft, lab, swap_place(strs(e, "places"), k, to))
            n += 1
    target = draft.need(to)
    target["criteria"] = as_list(dict.fromkeys(labels_of(target.get("criteria")) + labels_of(fp.get("criteria"))))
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
    ev = verified_words(draft, t, a, missing="taking an item out of a part needs the buyer's words that show it does not belong there, copied exactly "
                                     '("buyer_words"). To place it somewhere as well, use add_place; when the documents do not settle it, ask the customer')
    check_unknown(draft, t, labels)
    check_placed_at(draft, t, labels, frm=frm)
    if to == WHOLE:
        check_not_whole(t, draft, labels, how="Send those items to a part, or leave them out")
    for x in labels:
        set_places(draft, x, [to] if to == WHOLE else swap_place(draft.places(x), frm, to))
        draft.moved.add(x)
    draft.n_moved += len(labels)
    draft.evidence = ev
    return (f"Moved {len(labels)} item(s) ({listed(labels, 6)}) from {draft.name(frm)} to {draft.name(to)}"
            f" (the buyer's words: \"{ev['buyer_words']}\")")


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
    if not isinstance(to, str) or to not in draft.targets():
        raise Refuse(f'{t}: to {to!r} is not a part, a group or "whole". Choose one of: {", ".join(draft.targets())}')
    check_unknown(draft, t, labels)
    check_can_add(draft, t, labels, to=to)
    for x in labels:
        set_places(draft, x, draft.places(x) + [to])
    draft.n_added += len(labels)
    return f"Also placed {len(labels)} {plural(len(labels))} ({listed(labels, 6)}) at {draft.name(to)}"


def check_can_add(draft: Draft, t: str, labels: list[str], *, to: str) -> None:
    """Each item sits somewhere now, not at `to`, and not at "whole" (which stands alone)."""
    nowhere = [x for x in labels if not draft.places(x)]
    if nowhere:
        raise Refuse(f"{t}: {', '.join(nowhere)} sit(s) nowhere now, so there is no place to add to. "
                     "Settle the finding another way, or ask the customer")
    there = [x for x in labels if to in draft.places(x)]
    if there:
        raise Refuse(f"{t}: {', '.join(there)} already sit(s) at {draft.name(to)}; nothing was applied. Send only items that do not sit there")
    if to == WHOLE:
        multi = [x for x in labels if draft.places(x)]
        raise Refuse(f'{t}: "whole" stands alone, but {", ".join(multi)} already sit(s) at another place. Send to as a part key')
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
    alone = [x for x in labels if len(draft.places(x)) < 2]
    if alone:
        raise Refuse(f"{t}: {', '.join(alone)} {'has' if len(alone) == 1 else 'have'} no other place: use move_items, or ask the customer")
    ev = verified_words(draft, t, a, missing="taking an item out of a part needs the buyer's words that show it does not belong there, copied exactly "
                                     '("buyer_words"). When the documents do not settle it, ask the customer, or leave the item where it is')
    for x in labels:
        set_places(draft, x, [p for p in draft.places(x) if p != frm])
        draft.moved.add(x)
    draft.n_removed += len(labels)
    draft.evidence = ev
    return f"Took {len(labels)} {plural(len(labels))} ({listed(labels, 6)}) out of {draft.name(frm)} (the buyer's words: \"{ev['buyer_words']}\")"


# ---- asking, leaving, reading
def ask_customer(draft: Draft, a: Rec) -> str:
    t = "ask_customer"
    q, kind = a["question"], a["kind"]
    if draft.findings[text(a, "finding")].get("answer"):
        raise Refuse(f"{t}: the customer already answered this finding: settle it by their answer with the other tools, or call no_change with the reason")
    if kind != "part":
        raise Refuse(f'{t}: kind must be "part" (the options are keys of parts of the outline); got {kind!r}')
    opts = check_options(draft, t, a["options"])
    f = draft.findings[text(a, "finding")]
    check_same_choice(draft, t, opts=opts, finding=text(f, "id"))
    question = check_question(t, q)
    check_names_no_option(draft, t, question, opts=opts)
    if any(x["finding"] == f["id"] for x in draft.questions):
        raise Refuse(f"{t}: finding {f['id']} already has a question; one question per finding")
    f["state"], f["reason"] = "asked", text(a, "reason").strip()
    draft.questions.append({"question": question, "kind": "part", "options": [{"key": o, "label": draft.option_label(o)} for o in opts],
                            "finding": f["id"], "reason": text(a, "reason").strip()})
    return f"Asked the customer: {question} Options: {', '.join(opts)}"


def check_options(draft: Draft, t: str, opts: Json) -> list[str]:
    """2 to 12 different keys of parts of the outline."""
    if not isinstance(opts, list) or any(not isinstance(x, str) for x in opts):
        raise Refuse(f"{t}: options must be a list of part keys")
    names = labels_of(opts)
    if not 2 <= len(names) <= 12:
        why = ("; with one option, there is nothing to ask: go on with it" if len(names) == 1
               else "; with none, there is nothing to ask" if not names else "; keep the 12 most likely")
        raise Refuse(f"{t}: options: give 2 to 12 part keys to choose between, not {len(names)}{why}")
    rep = [o for o in dict.fromkeys(names) if names.count(o) > 1]
    if rep:
        raise Refuse(f"{t}: options: {', '.join(rep)} given twice; every option must be different")
    unknown = [o for o in names if not draft.part(o)]
    if unknown:
        raise Refuse(f"{t}: options: no part {', '.join(repr(u) for u in unknown)}; use part keys of the outline ({', '.join(draft.keys())})")
    return names


def check_same_choice(draft: Draft, t: str, *, opts: list[str], finding: str) -> None:
    """A choice between these parts is asked once: another finding that ends in the same options waits on the same answer."""
    for x in draft.questions:
        if x["finding"] != finding and {text(o, "key") for o in recs(x, "options")} == set(opts):
            raise Refuse(f"{t}: the customer is already asked to choose between {', '.join(opts)} (finding {x['finding']}); "
                         "one question per choice. This finding waits on the same answer: call no_change for it with that as the reason.")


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


def check_names_no_option(draft: Draft, t: str, q: str, *, opts: list[str]) -> None:
    """The question does not name an option by its key or its title: the card shows every option."""
    for o in opts:
        for nm in (o, text(draft.need(o), "title")):
            if re.search(r"(?<![\w.-])" + re.escape(nm) + r"(?![\w-])", q, re.I):
                raise Refuse(f"{t}: question: must not name the option {nm}; the card shows every option, so ask without listing them, "
                             'for example "Which part answers this?"')


def no_change(draft: Draft, a: Rec) -> str:
    f = draft.findings[text(a, "finding")]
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
    "set_returned_as": set_returned_as, "add_part": add_part, "remove_part": remove_part, "ask_customer": ask_customer,
    "no_change": no_change, "read_section": read_section,
}
