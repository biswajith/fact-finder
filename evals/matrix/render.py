"""Write evals/matrix/<name>.md, the readable page of a reference set, from <name>.json.

python evals/matrix/render.py caldera"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).parent


def _cites(cs):
    return ", ".join(c["at"] for c in cs)


def _places(targets):
    out = []
    for t in targets:
        f = t["from"]
        out.append(t["to"] + ("" if f == "block" else " (judgement)" if f == "judgement" else f" ({f})"))
    return "; ".join(out)


def _row(r):
    text = r["text"].replace("|", "/")
    if r.get("note"):
        text += f" *Note: {r['note']}.*"
    places = _places(r["targets"]) if "why" not in r else r["why"]
    return f"| {r['id']} | {text} | {r['priority'] or '–'} | {places} | {_cites(r['cites'])} |"


def render(ref) -> str:
    rows, outside = ref["requirements"], ref.get("outside", [])
    lines = [
        f"# {ref['rfp']}: compliance matrix reference",
        "",
        f"Generated from the JSON file by `render.py`. Status: {ref['status']}. Bid `{ref['bid']}`. Format and counting"
        " rules: `README.md`.",
        "",
        f"**{len(rows)} requirements in the matrix, {len(outside)} binding rules outside the proposal,"
        f" {len(ref['blocks'])} blocks, {len(ref['outline'])} outline parts, {len(ref['conflicts'])} conflicts.**",
        "",
    ]
    if ref.get("decisions"):
        lines += ["## Decisions", ""] + [f"- {d}" for d in ref["decisions"]] + [""]
    lines += ["## Outline", "", "| ID | Part | Title | Limit | Scored under |", "| --- | --- | --- | --- | --- |"]
    lines += [f"| {o['id']} | {o['label']} | {o['title']} | {o['limit']} | {', '.join(o['criteria'])} |" for o in ref["outline"]]
    for c in ref["combined"]:
        lines += ["", f"Combined: {', '.join(c['parts'])}, {c['limit']} ({c['cite']['at']})."]
    lines += ["", "## Conflicts", ""] + [f"- {c['what']} ({_cites(c['cites'])})" for c in ref["conflicts"]]
    lines += ["", "## Blocks and their requirements", ""]
    head = ["| ID | Requirement | Priority | Answered in | Cites |", "| --- | --- | --- | --- | --- |"]
    for b in ref["blocks"]:
        mine = [r for r in rows if r["block"] == b["label"]]
        out = [r for r in outside if r["block"] == b["label"]]
        where = ", ".join(b["target"]) or "nothing in the proposal"
        how = f" ({b['target_cite']['at']})" if b["target_cite"] else " (judgement)" if b["target"] else ""
        lines += [f"### {b['label']}", f"`{b['doc']}` from {b['start'][0]['at']}. Kind **{b['kind']}**. Answered in"
                  f" **{where}**{how}.", ""]
        lines += (head + [_row(r) for r in mine]) if mine else ["No rows."]
        if out:
            lines += ["", "Outside the matrix:", ""] + head + [_row(r) for r in out]
        lines.append("")
    lines += ["## What the reference found about the design", ""] + [f"- {n}" for n in ref["notes"]]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    name = sys.argv[1]
    ref = json.loads((HERE / f"{name}.json").read_text())
    (HERE / f"{name}.md").write_text(render(ref))
