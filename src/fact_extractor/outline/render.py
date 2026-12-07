"""Step 6 of the outline: the outline as text (Markdown), for the customer to read and download.

A pure function of what the run decided (`state.Run`): the same run gives the same text. Wording is the trial's (docs/outline-how-it-works.md).
"""

from __future__ import annotations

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
        if not isinstance(lab, str) or lab in self.shown or lab not in self.run.by_label:
            return str(lab)
        self.shown.add(lab)
        return f"{lab} ({one_line(self.run.by_label[lab].item.text, 160)})"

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
    """The findings that were left as they are or not settled."""
    out: list[str] = []
    for f in findings:
        state = text(f, "state")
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
        wr.w += ["", f"- {q['question']} (finding {q['finding']})"] + [f"  - {o['label']}" for o in recs(q, "options")] + ["  - None of these"]
    if not recs(rep, "questions"):
        wr.w.append("- none")
    if wr.run.answers:
        wr.w += ["", "### Answered questions"]
        for a in wr.run.answers:
            wr.w += ["", f"- {a['question']} (finding {a['finding']})", f"  - Answer: {a['answer']}"]
    wr.w += ["", "### Findings left as they are", *_finding_lines(findings)]


def _gates(wr: _Writer) -> None:
    r = wr.run
    wr.w += ["", "## Pass/fail conditions"]
    for x in r.gathered.items:
        if x.item.list == "gate":
            p = r.placed.get(x.label)
            at = "not placed" if not p else f"{p['status']}: {p['reason']}" if not p["places"] else ", ".join(strs(p, "places"))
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
        wr.w += [f"Due: {due['value']}" + (f" ({due['doc']})" if due["doc"] else ""), ""]
    wr.w += [f"- {wr.label(lab)}: {r.placed[lab]['reason']}" for lab, b in r.where.items() if b == "sending"]


def _attachments(wr: _Writer) -> None:
    wr.w += ["", "## Attachments only to be read"]
    for a in recs(wr.run.structure, "attachments"):
        if a.get("decision") == "read only":
            wr.w.append(f"- {a.get('ref')}: {a.get('what')} - {a.get('reason')}")


def _plan_lines(wr: _Writer, d: Rec) -> None:
    wr.w += ["", f"What it is: {d.get('what_it_is', '')}", "", "Must show:"]
    wr.w += [f"- {m.get('text')} [{', '.join(wr.label(x) for x in labels_of(m.get('labels')))}]" for m in recs(d, "must_show")]
    sp = sub(d, "split")
    if sp.get("decision") == "split":
        wr.w += ["", "At section level:"] + [f"- {wr.label(x)}" for x in labels_of(sp.get("at_part_level"))] + ["", "Subsections:"]
        for s in recs(sp, "subsections"):
            wr.w.append(f"- {s.get('title')}{' (proposed)' if s.get('proposed') else ''}: {', '.join(labels_of(s.get('labels')))}")
    else:
        wr.w += ["", f"No split. {sp.get('reason', '')}"]
    wr.w += ["", "Items and what to say:"]
    wr.w += [f"- {wr.label(r.get('label'))}: " + (f"Nothing to write: {r.get('say')}" if r.get("nothing_to_write") is True else f"{r.get('say')}")
             for r in recs(d, "items")]
    wr.w += ["", "Risks:"] + [f"- {r}" for r in items(d, "risks")]


def _part_block(wr: _Writer, p: Rec) -> None:
    r = wr.run
    k = text(p, "key")
    scored = ", ".join(wr.label(c) for c in labels_of(p.get("criteria"))) or "none"
    wr.w += ["", f"### {k} {p.get('title')} ({p.get('kind')}{', proposed' if p.get('proposed') else ''})",
             f"Limit: {p.get('limit') or 'none'}. Scored under: {scored}.",
             "Comes from: " + ("; ".join(wr.cite(c) for c in labels_of(p.get("cite"))) or "nothing cited") + ".",
             f"From the buyer's item {', '.join(labels_of(p['from']))}." if p.get("from") else "Added (proposed)."]
    if r.returned.get(k):
        wr.w.append(f"Returned as: {'; '.join(r.returned[k])}.")
    pl = r.plans.get(k)
    if not pl or not pl["plan"]:
        wr.w.append("No plan (the call gave nothing usable).")
        return
    _plan_lines(wr, sub(pl, "plan"))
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
    ents = r.gathered.items
    wr.w += ["", "## Applies to the whole response"] + [f"- {wr.label(x.label)}" for x in ents if r.where.get(x.label) == "whole"]
    wr.w += ["", "## Not scoring criteria"] + [f"- {wr.label(x.label)}: {r.placed[x.label]['reason']}"
                                                for x in ents if r.where.get(x.label) == "not_criteria"]
    wr.w += ["", "## Left out"] + [f"- {wr.label(lab)}: {r.placed[lab]['reason']}" for lab, b in r.where.items() if b == "left_out"]
    wr.w += ["", "## Needs no response, for you to check"] + [f"- {wr.label(x.label)}: {r.placed[x.label]['reason']}"
                                                              for x in ents if r.where.get(x.label) == "no_response"]
    wr.w += ["", "## Not placed (no answer)"] + [f"- {wr.label(lab)}" for lab in r.still]


def render_outline(run: Run) -> str:
    """The outline of a finished run as Markdown."""
    wr = _Writer(run)
    for step in (_head, _checked, _gates, _returns, _sending, _attachments, _parts, _tail):
        step(wr)
    return "\n".join(wr.w) + "\n"
