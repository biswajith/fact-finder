"""Step 6 of the outline: the outline as text (Markdown), for the customer to read and download.

A pure function of what the run decided (`state.Run`): the same run gives the same text. The labels are the 2026-12-07 redesign's
(DECISIONS 9.48; docs/outline-how-it-works.md).
"""

from __future__ import annotations

from collections.abc import Sequence

from ..domain.records import Rec, items, recs, strs, sub, text
from .gather import LIST_NAME, one_line
from .shaping import labels_of
from .state import Run


class _Writer:
    """The lines of the outline, and the rule that a label is written with its text the first time it is shown."""

    def __init__(self, run: Run) -> None:
        self.run = run
        self.w: list[str] = []
        self.shown: set[str] = set()
        g = run.gathered
        self.refs = {text(h, "ref"): f"{text(h, 'ref')} {text(h, 'title')} (d{h['doc_no']} p{h['page']})" for h in g.headings}
        self.refs.update({text(t, "ref"): f"{text(t, 'ref')} table under {text(t, 'section') or 'no heading'} (d{t['doc_no']} p{t['page']})"
                          for t in g.tables})

    def label(self, lab: object) -> str:
        """A label, with its text the first time; a pass/fail condition that is also a requirement names that twin."""
        x = self.run.by_label.get(lab) if isinstance(lab, str) else None
        if x is None:
            return str(lab)
        name = f"{lab} (pass/fail; also {x.twin})" if x.item.list == "gate" and x.twin else str(lab)
        if lab in self.shown:
            return name
        self.shown.add(str(lab))
        return f"{name} ({one_line(x.item.text, 160)})"

    def once(self, labs: Sequence[str]) -> list[str]:
        """The labels to list: an R twin is left out, its G twin stands for both."""
        twins = self.run.gathered.twins
        return [lab for lab in labs if lab not in twins]

    def cite(self, c: object) -> str:
        return self.refs.get(str(c), str(c))


def _head(wr: _Writer) -> None:
    r = wr.run
    found = r.found
    pres = f"{found.get('prescribed')}. {found.get('why', '')}" if found else "not found: the step failed"
    wr.w += [f"# Outline for {r.about}", "", f"Buyer prescribes the outline: {pres}", "",
             f"Structure source: {r.structure.get('source', 'none')}. {r.structure.get('why', '')}", ""]
    if r.structure_problems:
        wr.w += ["Structure problems: " + "; ".join(r.structure_problems), ""]
    wr.w += ["## Coverage"]
    for lst, t in r.totals.items():
        wr.w.append(f"- {LIST_NAME[lst]}: {t['total']} in all; {t['in_parts']} placed in parts, {t['group']} at a group of parts, "
                    f"{t['whole']} whole response, {t['left_out']} left out, {t['sending']} packaging and sending, "
                    f"{t['no_response']} need no response, "
                    f"{t['not_criteria']} not scoring criteria, {t['not_placed']} not placed")


def _finding_lines(findings: list[Rec]) -> list[str]:
    """The findings that were left as they are or not settled; the customer's instructions are listed under their own heading."""
    out: list[str] = []
    for f in findings:
        state = text(f, "state")
        if text(f, "check") == "I":
            continue
        if state == "left":
            out.append(f"- {f['id']} {f['what']}: left as it is. {f.get('reason', '')}")
        elif state in ("open", "not settled"):
            out.append(f"- {f['id']} {f['what']}: not settled." + (f" {f['reason']}" if f.get("reason") else ""))
    return out or ["- none"]


def _pairs(rep: Rec, key: str) -> str:
    """The (key, title) pairs of the repair record, as "S1 Title; S2 Title"."""
    return "; ".join(f"{p[0]} {p[1]}" for p in items(rep, key) if isinstance(p, list))


def _checked(wr: _Writer) -> None:
    rep = wr.run.repair
    if not rep:
        return
    findings, changes = recs(rep, "findings"), recs(rep, "changes")
    wr.w += ["", "## What was checked and changed", "",
             f"Parts before ({rep['parts_before']}): " + _pairs(rep, "before_titles"),
             f"Parts after ({rep['parts_after']}): " + _pairs(rep, "after_titles"), "",
             f"{len(findings)} findings, {len(changes)} changes, {len(items(rep, 'refusals'))} refused calls, "
             f"{rep['turns']} turns, {rep['moved_items']} items now placed differently ({rep['places_added']} also placed, "
             f"{rep['places_removed']} taken out of a part, {rep['items_moved']} moved).", ""]
    wr.w += [f"- {c['did']} (finding {c['finding']}: {c['reason']})" for c in changes] or ["- No change was made."]
    wr.w += ["", "### Questions for you"]
    for q in recs(rep, "questions"):
        wr.w += ["", *_question_lines(q)]
    if not recs(rep, "questions"):
        wr.w.append("- none")
    if wr.run.answers:
        wr.w += ["", "### Answered questions"]
        for a in wr.run.answers:
            left = "" if a.get("changed", True) is not False else " (the outline was left as it is)"
            wr.w += ["", f"- {a['question']} (finding {a['finding']})", f"  - Answer: {a['answer']}{left}"]
    if wr.run.instructions:
        wr.w += ["", "### Your instructions", "", *_instruction_lines(wr.run.instructions)]
    wr.w += ["", "### Findings left as they are", *_finding_lines(findings)]


def _instruction_lines(instructions: list[Rec]) -> list[str]:
    """One line an instruction of the customer, with its state and why it is not applied, then what it did."""
    out: list[str] = []
    for i in instructions:
        state, reason = text(i, "state"), text(i, "reason")
        now = f"withdrawn on {text(i, 'withdrawn_at')[:10]}" if state == "withdrawn" else state + (f": {reason}" if reason else "")
        out.append(f'- {text(i, "id")}: "{one_line(text(i, "words"))}": {now}')
        out += [f"  - {d}" for d in strs(i, "did")]
    return out


def _question_lines(q: Rec) -> list[str]:
    """One open question: what was found, the buyer's words on each side, why the documents do not settle it, and each option with
    what choosing it changes."""
    words = "; ".join(f'"{text(w, "words")}" ({text(w, "found_in")})' for w in recs(q, "buyer_words"))
    out = [f"- {q['question']} (finding {q['finding']})", f"  What was found: {text(q, 'found')}", f"  The buyer's words: {words}",
           f"  Why the documents do not settle it: {text(q, 'why_open')}"]
    out += [f"  - {text(o, 'key')}. {text(o, 'text')}" + (f" (changes the outline: {text(o, 'did')})" if text(o, "did") else "")
            for o in recs(q, "options")]
    return out + ["  - None of these"]


def _main_text(p: Rec) -> str:
    """Where a placed item is: "main S1; also S2, S3" (an evaluation statement: its places)."""
    m, places = text(p, "main"), strs(p, "places")
    if not m:
        return ", ".join(places)
    also = [k for k in places if k != m]
    return f"main {m}" + (f"; also {', '.join(also)}" if also else "")


def _gates(wr: _Writer) -> None:
    r = wr.run
    wr.w += ["", "## Pass/fail conditions"]
    for x in r.gathered.items:
        if x.item.list == "gate":
            p = r.placed.get(x.label)
            at = "not placed" if not p else f"{p['status']}: {p['reason']}" if not p["places"] else _main_text(p)
            wr.w.append(f"- {wr.label(x.label)}: {at}")


def _returns(wr: _Writer) -> None:
    r = wr.run
    wr.w += ["", "## What to return"]
    for p in r.parts:
        if p.get("kind") != "section":
            wr.w.append(f"- {p['key']} {p.get('title')} ({p['kind']}){' - limit: ' + str(p['limit']) if p.get('limit') else ''}")
    for q in recs(r.structure, "returned_as") if r.returned else []:
        wr.w.append(f"- {q.get('name')} (file; answers {', '.join(labels_of(q.get('parts')))}) - {q.get('why')}")


def _sending(wr: _Writer) -> None:
    r = wr.run
    wr.w += ["", "## Packaging and sending"]
    due = r.gathered.due
    if due:
        wr.w += [f"Due: {text(due, 'value')}{_due_source(due)}", ""]
    wr.w += [f"- {wr.label(lab)}: {_reason(r, lab)}" for lab in wr.once(_in(r, "sending"))]


def _due_source(due: Rec) -> str:
    """Where the due date comes from, in brackets: the document, the team (and when), or our own records (never named)."""
    source = text(due, "source")
    if source == "team":
        return f" (set by the team on {text(due, 'set_on')})"
    if source == "internal":
        return " (from our own records)"
    return f" ({text(due, 'doc')})" if text(due, "doc") else ""


def _in(r: Run, bucket: str) -> list[str]:
    """The labels that went to a bucket, in the order of the lists."""
    return [x.label for x in r.gathered.items if r.where.get(x.label) == bucket]


def _reason(r: Run, lab: str) -> str:
    return text(r.placement(r.by_label[lab]) or {}, "reason")


def _attachments(wr: _Writer) -> None:
    wr.w += ["", "## Attachments only to be read"]
    for a in recs(wr.run.structure, "attachments"):
        if a.get("decision") == "read only":
            wr.w.append(f"- {a.get('ref')}: {a.get('what')} - {a.get('reason')}")


def _plan_lines(wr: _Writer, d: Rec, also: Rec) -> None:
    """The plan of a part; the items only mentioned here (`also`: label -> where they are answered in full) under their own heading."""
    wr.w += ["", f"What it is: {d.get('what_it_is', '')}", "", "Must show:"]
    wr.w += [f"- {m.get('text')} [{', '.join(wr.label(x) for x in labels_of(m.get('labels')))}]" for m in recs(d, "must_show")]
    sp = sub(d, "split")
    if sp.get("decision") == "split":
        wr.w += ["", "At section level:"] + [f"- {wr.label(x)}" for x in labels_of(sp.get("at_part_level"))] + ["", "Subsections:"]
        for s in recs(sp, "subsections"):
            wr.w.append(f"- {s.get('title')}{' (proposed)' if s.get('proposed') else ''}: {', '.join(labels_of(s.get('labels')))}")
    else:
        wr.w += ["", f"No split. {sp.get('reason', '')}"]
    rows = recs(d, "items")
    wr.w += ["", "Items and what to say:"]
    wr.w += [f"- {wr.label(r.get('label'))}: " + (f"Nothing to write: {r.get('say')}" if r.get("nothing_to_write") is True else f"{r.get('say')}")
             for r in rows if r.get("label") not in also]
    mentioned = [r for r in rows if r.get("label") in also]
    if mentioned:
        wr.w += ["", "Also mention (answered in full elsewhere):"]
        wr.w += [f"- {wr.label(r.get('label'))}: {r.get('say')} (answered in full at {also[str(r.get('label'))]})" for r in mentioned]
    wr.w += ["", "Risks:"] + [f"- {r}" for r in items(d, "risks")]


def _part_head(wr: _Writer, p: Rec) -> list[str]:
    """A part's heading and what it is: its limit, what scores it, what it is for, where it comes from, what it is returned as."""
    r = wr.run
    k = text(p, "key")
    scored = ", ".join(wr.label(x.label) for x in r.part_criteria.get(k, [])) or "none"
    whole = ' Also scored across the whole response: see "Scored across the whole response".' if r.whole_criteria else ""
    return ["", f"### {k} {p.get('title')} ({p.get('kind')}{', proposed' if p.get('proposed') else ''})",
            *([f"The buyer's title: {text(p, 'buyer_title')}."] if text(p, "buyer_title") else []),
            f"Limit: {p.get('limit') or 'none'}. Scored under: {scored}.{whole}",
            *([f"What it is for: {text(p, 'purpose')}."] if text(p, "purpose") else []),
            "Comes from: " + ("; ".join(wr.cite(c) for c in labels_of(p.get("cite"))) or "nothing cited") + ".",
            f"From the buyer's item {', '.join(labels_of(p['from']))}." if p.get("from") else "Added (proposed).",
            *([f"Returned as: {'; '.join(text(f, 'name') for f in r.returned[k])}."] if r.returned.get(k) else []),
            *([_guidance_line(r.guidance[k])] if r.guidance.get(k) else [])]


def _guidance_line(given: list[Rec]) -> str:
    """The customer's instructions a part's plan follows, in their words."""
    return "Your instructions for it: " + "; ".join(f'"{one_line(text(i, "words"))}" ({text(i, "id")})' for i in given)


def _part_block(wr: _Writer, p: Rec) -> None:
    r = wr.run
    k = text(p, "key")
    wr.w += _part_head(wr, p)
    pl = r.plans.get(k)
    if not pl or not pl["plan"]:
        wr.w.append("No plan (the call gave nothing usable).")
        return
    also: Rec = {x.label: r.main_words(x) for x in r.also_items.get(k, [])}
    _plan_lines(wr, sub(pl, "plan"), also)
    if pl["check"]:
        wr.w += ["", "Checks failed: " + "; ".join(strs(pl, "check"))]


def _parts(wr: _Writer) -> None:
    r = wr.run
    wr.w += ["", "## Parts"]
    by_key = {text(p, "key"): p for p in r.parts}
    group_of = {k: g for g in r.groups for k in labels_of(g.get("parts"))}
    done: set[str] = set()
    for p in r.parts:
        g = group_of.get(text(p, "key"))
        if g is None:
            _part_block(wr, p)
        elif text(g, "key") not in done:
            done.add(text(g, "key"))
            wr.w += ["", f"## {g.get('title')} ({g['key']})", "", f"Applies to all of {g.get('title')}:"]
            wr.w += [f"- {wr.label(x.label)}" for x in r.group_rules.get(text(g, "key"), [])] or ["- nothing placed here"]
            for k in labels_of(g.get("parts")):
                if k in by_key:
                    _part_block(wr, by_key[k])


def _tail(wr: _Writer) -> None:
    r = wr.run
    whole = _in(r, "whole")
    crit = {x.label for x in r.gathered.place_criteria}
    wr.w += ["", "## Applies to the whole response"] + [f"- {wr.label(lab)}" for lab in wr.once(whole) if lab not in crit]
    wr.w += ["", "## Scored across the whole response"] + [f"- {wr.label(lab)}" for lab in whole if lab in crit]
    wr.w += ["", "## Not scoring criteria"] + [f"- {wr.label(lab)}: {_reason(r, lab)}" for lab in _in(r, "not_criteria")]
    for title, b in (("## Left out", "left_out"), ("## Needs no response, for you to check", "no_response")):
        wr.w += ["", title] + [f"- {wr.label(lab)}: {_reason(r, lab)}" for lab in wr.once(_in(r, b))]
    wr.w += ["", "## Not placed (no answer)"] + [f"- {wr.label(lab)}" for lab in wr.once(r.still)]


def render_outline(run: Run) -> str:
    """The outline of a finished run as Markdown."""
    wr = _Writer(run)
    for step in (_head, _checked, _gates, _returns, _sending, _attachments, _parts, _tail):
        step(wr)
    return "\n".join(wr.w) + "\n"
