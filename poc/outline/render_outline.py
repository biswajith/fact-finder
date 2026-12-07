"""Render one trial run's saved answers as a readable HTML page."""
import json, re, sys, html, glob
from pathlib import Path
run, out, title = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
extra_note = sys.argv[4] if len(sys.argv) > 4 else ""
e = html.escape
J = lambda p: json.loads(Path(p).read_text())
def ans(name):
    """Answer for a step; the asked-again answer wins when it exists and is valid JSON."""
    for n in (name + "-again", name):
        f = run / f"steps/{n}.answer.txt"
        if f.exists() and f.read_text().strip():
            try: return json.loads(f.read_text())
            except ValueError: pass
    return {}
struct = ans("2-structure"); report = J(run / "report.json")
draft_after = J(run / "draft-after.json") if (run / "draft-after.json").exists() else None
draft_before = J(run / "draft-before.json") if (run / "draft-before.json").exists() else None
if draft_after:  # the repaired outline: parts, files, groups and placements as they stand at the end
    for k_ in ("parts", "returned_as", "not_parts", "groups", "criteria_whole"):
        struct[k_] = draft_after.get(k_, struct.get(k_))
frf = run / "1b-from-reading.json"
pitems = {f"P{i}": x for i, x in enumerate(J(frf).get("parts", []), 1)} if frf.exists() else {}
items = {}
for line in (run / "items.md").read_text().splitlines():
    m = re.match(r"- \*\*([RCG]\d+)\*\* \(([^)]*)\) (.*?)(?:  _(.*)_)?$", line)
    if m:
        meta = m.group(4) or ""
        h = re.search(r"heading: (.*?)(?:; matrix:|$)", meta)
        items[m.group(1)] = {"kind": m.group(2), "text": m.group(3).strip(), "heading": h.group(1) if h else ""}
place = {}
if draft_after:
    place = {l: v for l, v in draft_after["placements"].items() if l[0] != "C"}  # criteria are shown under "Scored under"
for f in ([] if draft_after else sorted(glob.glob(str(run / "steps/3-place-*.answer.txt")))):
    n = Path(f).name[:-len(".answer.txt")]
    if n.endswith("-again"): continue
    for p in ans(n).get("placements", []):  # an "-again" answer overrides only the labels it re-answers
        place[p["label"]] = p
ret_by_part = {}
for q in struct.get("returned_as") or []:
    if isinstance(q, dict):
        for k in q.get("parts") or []: ret_by_part.setdefault(k, []).append(q.get("name", ""))
parts = struct["parts"]; groups = struct.get("groups", []); pk = {p["key"] for p in parts}; gk = {g["key"]: g for g in groups}
plans = {p["key"]: ans(f"5-plan-{p['key']}") for p in parts}
KIND = {"section": "Section to write", "form": "Form to complete", "attachment": "Document to attach", "table": "Table to fill in"}
LIST = {"R": "req", "C": "crit", "G": "gate"}
def chip(l):
    it = items.get(l, {}); return f'<span class="chip {LIST.get(l[0], "")}" title="{e(it.get("text", ""))}">{l}</span>'
def chips(ls): return " ".join(chip(l) for l in ls or [])
def item_row(l, say="", nothing=False):
    it = items.get(l, {}); tag = {"R": "Requirement", "C": "Scoring criterion", "G": "Pass/fail"}[l[0]]
    mand = ' <span class="mand">mandatory</span>' if "mandatory" in it.get("kind", "") else ""
    if nothing: s = '<div class="say muted">Nothing to write: ' + e(re.sub(r"^nothing to write:?\s*", "", say, flags=re.I)) + '</div>'
    else: s = f'<div class="say">{e(say)}</div>' if say else ""
    return f'<li class="item {LIST[l[0]]}"><div class="ihead">{chip(l)} <span class="tag">{tag}</span>{mand}</div>{s}<div class="src">Buyer\'s words: {e(it.get("text", ""))}</div></li>'
def where(l):
    ps = place.get(l, {}).get("places") or []
    names = []
    for p in ps:
        if p == "whole": names.append("the whole response")
        elif p in gk: names.append("all of " + gk[p]["title"])
        else: names.append(next((x["title"] for x in parts if x["key"] == p), p))
    return names
nocrit = {n["label"]: n.get("reason", "") for n in struct.get("not_criteria", [])}
def status(l): return place.get(l, {}).get("status", "left out")
unplaced = [l for l in items if l[0] != "C" and not place.get(l, {}).get("places")]
left = [l for l in unplaced if status(l) != "no response"]
noresp = [l for l in unplaced if status(l) == "no response"]
whole = [l for l in items if place.get(l, {}).get("places") == ["whole"] and l[0] != "C"] + [c for c in struct.get("criteria_whole", []) if c in items]
tot = report["items_per_list"]
def cov(name, k):
    t = tot[k]; inn = t.get("in_parts", 0) + t.get("group", 0) + t.get("whole", 0)
    return f'<div class="stat"><b>{inn} of {t["total"]}</b><span>{name} placed</span><small>{t.get("left_out", 0)} left out · {t.get("no_response", 0)} need no response · {t.get("not_placed", 0)} not placed</small></div>'
H = []
H.append(f'<h1>{e(title)}</h1><p class="sub">Writing instructions for the response: what goes where, what each part must show, and what was left out.</p>')
H.append(f'<div class="note"><b>Trial output, not the app.</b> Written by the trial script in one run ({e(report["model"])}, {report["calls_total"]} model calls, {round(report["seconds"])} seconds). A single run is noisy. Our own notes from calls and deal notes are not in it. ' + e(extra_note) + '</div>')
H.append(f'<p><b>Structure:</b> {"the buyer\'s" if struct["source"] == "buyer" else e(struct["source"])}. {e(struct.get("why", ""))}</p>')
H.append('<div class="stats">' + cov("requirements", "requirement") + cov("scoring criteria", "criterion") + cov("pass/fail conditions", "gate") + '</div>')
H.append('<p class="legend">' + '<span class="chip req">R</span> requirement <span class="chip crit">C</span> scoring criterion <span class="chip gate">G</span> pass/fail condition. Hover a label to read it.</p>')
rep = report.get("repair")
titles = {p["key"]: p["title"] for p in (draft_before or {}).get("parts", [])}
titles.update({p["key"]: p["title"] for p in parts})
def pchip(k): return f'<span class="chip part" title="{e(k)}">{e(titles.get(k, k))}</span>' if (k in titles) else chip(k)
if rep:
    H.append('<h2 id="checked">What was checked and changed</h2>')
    H.append(f'<p>{len(rep["findings"])} things were checked by code and by a review; {rep["parts_before"]} parts before, {rep["parts_after"]} after; {rep.get("moved_items", 0)} items now placed differently ({rep.get("places_added", 0)} also placed, {rep.get("places_removed", 0)} taken out of a part, {rep.get("items_moved", 0)} moved).</p>')
    H.append('<h4>Changes made</h4>' + ('<ul>' + "".join(f'<li>{e(c["did"])} <span class="why">Why: {e(c["reason"])}</span></li>' for c in rep["changes"]) + '</ul>' if rep["changes"] else '<p class="why">No change was made.</p>'))
    H.append('<h4>Questions for you</h4>')
    if rep["questions"]:
        for q in rep["questions"]:
            H.append(f'<div class="sub2"><b>{e(q["question"])}</b><ul class="choices">' + "".join(f'<li>{e(o["label"])}</li>' for o in q["options"]) + '<li><i>None of these</i></li></ul></div>')
    else: H.append('<p class="why">None.</p>')
    H.append('<h4>Left as it is</h4>')
    left_ = [f for f in rep["findings"] if f["state"] in ("left", "open")]
    H.append('<ul>' + "".join(f'<li>{e(f["what"])} ' + (f'<span class="why">Left as it is: {e(f.get("reason", ""))}</span>' if f["state"] == "left" else '<span class="tag prop">not settled</span>') + '</li>' for f in left_) + '</ul>' if left_ else '<p class="why">None.</p>')
H.append('<nav><b>Contents</b><ol>' + ('<li><a href="#checked">What was checked and changed</a></li>' if rep else ''))
if not groups:
    H.append("".join(f'<li><a href="#{p["key"]}">{e(p["title"])}</a></li>' for p in parts))
for g in groups:
    H.append(f'<li><a href="#{g["key"]}">{e(g["title"])}</a><ol>' + "".join(f'<li><a href="#{k}">{e(next(p["title"] for p in parts if p["key"] == k))}</a></li>' for k in g["parts"]) + '</ol></li>')
H.append('<li><a href="#whole">Applies to the whole response</a></li><li><a href="#left">Left out, for you to decide</a></li><li><a href="#noresp">Needs no response, for you to check</a></li>' + ('<li><a href="#notcrit">Not scoring criteria</a></li>' if nocrit else '') + ('<li><a href="#notparts">In the buyer\'s list but not a part</a></li>' if struct.get("not_parts") else '') + '<li><a href="#read">Buyer tables only to be read</a></li></ol></nav>')
H.append('<h2>Pass/fail conditions</h2><p>Missing one loses the bid. Each is shown with the parts that must meet it.</p><table><tr><th></th><th>Condition</th><th>Where it is met</th></tr>')
for l in [l for l in items if l[0] == "G"]:
    w = where(l); r = place.get(l, {}).get("reason", "")
    H.append(f'<tr><td>{chip(l)}</td><td>{e(items[l]["text"])}</td><td>{"<br>".join(e(x) for x in w) if w else "<i>Left out: " + e(r) + "</i>"}</td></tr>')
H.append('</table>')
H.append('<h2>What to return besides the written sections</h2><ul>' + "".join(f'<li><a href="#{p["key"]}">{e(p["title"])}</a> <span class="tag">{KIND[p["kind"]]}</span>{(" · " + e(p["limit"])) if p.get("limit") else ""}</li>' for p in parts if p["kind"] != "section") + "".join(f'<li>{e(q.get("name", ""))} <span class="tag">File to return</span> · answers: {e("; ".join(next((x["title"] for x in parts if x["key"] == k), k) for k in q.get("parts") or []))}</li>' for q in struct.get("returned_as") or [] if isinstance(q, dict)) + '</ul>')
def part_html(p):
    pl = plans[p["key"]]; sp = pl.get("split", {}); say = {i["label"]: i.get("say", "") for i in pl.get("items", [])}; nth = {i["label"] for i in pl.get("items", []) if i.get("nothing_to_write")}
    mine = [l for l in items if p["key"] in (place.get(l, {}).get("places") or [])]
    o = [f'<section class="part" id="{p["key"]}"><h3>{e(p["title"])} <span class="tag">{KIND[p["kind"]]}</span></h3>']
    if p.get("proposed"): o.append('<p><span class="tag prop">proposed by the planner</span></p>')
    else:
        o.append('<p><span class="tag buyer">the buyer\'s part</span></p>')
        fr = [pitems[x].get("title", x) if x in pitems else x for x in p.get("from", [])]
        if fr: o.append('<p class="meta">From the buyer\'s list: ' + "; ".join(e(t) for t in fr) + '</p>')
    if ret_by_part.get(p["key"]): o.append('<p class="meta"><b>Returned as:</b> ' + "; ".join(e(n) for n in ret_by_part[p["key"]]) + '</p>')
    if p.get("note"): o.append(f'<p class="why">{e(p["note"])}</p>')
    meta = []
    if p.get("limit"): meta.append(f'<b>Limit:</b> {e(p["limit"])}')
    if p.get("criteria"): meta.append('<b>Scored under:</b> ' + "; ".join(f'{chip(c)} {e(items.get(c, {}).get("text", ""))}' for c in p["criteria"]))
    meta.append(f'<b>Items placed here:</b> {len(mine)}')
    o.append('<p class="meta">' + "<br>".join(meta) + '</p>')
    if pl.get("what_it_is"): o.append(f'<p>{e(pl["what_it_is"])}</p>')
    if pl.get("must_show"):
        o.append('<h4>What it must show</h4><ul>' + "".join(f'<li>{e(m["text"])} {chips(m.get("labels"))}</li>' for m in pl["must_show"]) + '</ul>')
    if pl.get("risks"):
        o.append('<h4>Risks</h4><ul class="risk">' + "".join(f'<li>{e(r)}</li>' for r in pl["risks"]) + '</ul>')
    if sp.get("decision") == "split":
        o.append(f'<h4>How it is divided</h4><p class="why">{e(sp.get("reason", ""))}</p>')
        at = sp.get("at_part_level") or []
        if at: o.append('<div class="sub2"><h5>For the whole section</h5><ul class="items">' + "".join(item_row(l, say.get(l, ""), l in nth) for l in at) + '</ul></div>')
        for s in sp.get("subsections", []):
            who = "proposed" if s.get("proposed") else "the buyer's subheading"
            o.append(f'<div class="sub2"><h5>{e(s["title"])} <span class="tag {"prop" if s.get("proposed") else "buyer"}">{who}</span></h5><ul class="items">' + "".join(item_row(l, say.get(l, ""), l in nth) for l in s.get("labels", [])) + '</ul></div>')
    else:
        if sp.get("reason"): o.append(f'<p class="why"><b>Not divided.</b> {e(sp["reason"])}</p>')
        if mine: o.append('<h4>What to write</h4><ul class="items">' + "".join(item_row(l, say.get(l, ""), l in nth) for l in mine) + '</ul>')
    o.append('</section>'); return "".join(o)
for g in groups:
    H.append(f'<h2 id="{g["key"]}">{e(g["title"])}</h2>')
    rules = [l for l in items if g["key"] in (place.get(l, {}).get("places") or [])]
    if rules: H.append(f'<details open class="rules"><summary>Rules for all of {e(g["title"])} ({len(rules)})</summary><ul class="items">' + "".join(item_row(l) for l in rules) + '</ul></details>')
    for k in g["parts"]: H.append(part_html(next(p for p in parts if p["key"] == k)))
loose = [p for p in parts if not any(p["key"] in g["parts"] for g in groups)]
if loose:
    H.append('<h2>' + ('Other parts' if groups else 'Parts') + '</h2>'); H += [part_html(p) for p in loose]
H.append(f'<h2 id="whole">Applies to the whole response ({len(whole)})</h2><ul class="items">' + "".join(item_row(l) for l in whole) + '</ul>')
def tbl(ls, hd): return '<table><tr><th></th><th>Item</th><th>' + hd + '</th></tr>' + "".join(f'<tr><td>{chip(l)}</td><td>{e(items[l]["text"])}</td><td>{e(place.get(l, {}).get("reason", ""))}</td></tr>' for l in ls) + '</table>'
H.append(f'<h2 id="left">Left out, for you to decide ({len(left)})</h2><p>Packaging, sending and conduct rules: no writer needs these in the response text. Each is shown with its reason, so you can ask for any of them to be put back in.</p>' + tbl(left, "Why it was left out"))
H.append(f'<h2 id="noresp">Needs no response, for you to check ({len(noresp)})</h2><p>The buyer only states a fact here, so nothing has to be written. Check that none of these hides a request.</p>' + tbl(noresp, "Why no response is needed"))
if nocrit:
    H.append(f'<h2 id="notcrit">Not scoring criteria ({len(nocrit)})</h2><p>Looked like scoring criteria but the planner decided they are not.</p><table><tr><th></th><th>Text</th><th>Why not</th></tr>' + "".join(f'<tr><td>{chip(l)}</td><td>{e(items.get(l, {}).get("text", ""))}</td><td>{e(r)}</td></tr>' for l, r in nocrit.items()) + '</table>')
if struct.get("not_parts"):
    H.append('<h2 id="notparts">In the buyer\'s list but not a part</h2><ul>' + "".join(f'<li><b>{e(pitems.get(n["label"], {}).get("title", n["label"]))}</b> ({e(n["label"])}): {e(n.get("reason", ""))}</li>' for n in struct["not_parts"]) + '</ul>')
ro = [a for a in struct.get("attachments", []) if a.get("decision") == "read only"]
H.append(f'<h2 id="read">Buyer tables only to be read ({len(ro)})</h2><ul>' + "".join(f'<li>{e(a.get("what", ""))}: {e(a.get("reason", ""))}</li>' for a in ro) + '</ul>')
CSS = """:root{--bg:#fbfaf7;--fg:#1d1d1b;--muted:#66655f;--line:#d6d3c9;--card:#fff;--soft:#f3f1ea;--req:#3b5ea8;--req-bg:#e7edf9;--crit:#2f7d5b;--crit-bg:#e6f2eb;--gate:#b3402f;--gate-bg:#f8e3df;--warn:#a86400;--warn-bg:#fbefd9;--acc:#7a4cc2;--acc-bg:#efe7fa}
html{color-scheme:light}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:980px;margin:0 auto;padding:40px 16px 80px}h1{font-size:2rem;line-height:1.2;margin:0 0 .3rem}h2{font-size:1.45rem;margin:3rem 0 .6rem;padding-top:1rem;border-top:2px solid var(--line)}
h3{font-size:1.2rem;margin:.1rem 0 .4rem}h4{font-size:1rem;margin:1.2rem 0 .3rem}h5{font-size:.98rem;margin:0 0 .4rem}.sub{color:var(--muted);margin:0 0 1.2rem}
.note{background:var(--warn-bg);border-left:4px solid var(--warn);border-radius:6px;padding:10px 14px;margin:1rem 0;font-size:.93rem}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin:1rem 0}.stat{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}.stat b{font-size:1.4rem;display:block}.stat span{display:block}.stat small{color:var(--muted)}
nav{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 16px;margin:1rem 0;font-size:.93rem}nav ol{margin:.3rem 0;padding-left:1.3rem}a{color:var(--req)}
table{border-collapse:collapse;width:100%;font-size:.92rem;background:var(--card);margin:.6rem 0}th,td{border:1px solid var(--line);padding:7px 9px;vertical-align:top;text-align:left}th{background:var(--soft)}
.part{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin:1.2rem 0}.meta{color:var(--muted);font-size:.92rem;margin:.2rem 0 .6rem}.why{color:var(--muted);font-size:.93rem}
.tag{display:inline-block;font-size:.72rem;font-weight:600;padding:.08em .55em;border-radius:999px;background:var(--soft);color:var(--muted);vertical-align:.12em}.tag.prop{background:var(--acc-bg);color:var(--acc)}.tag.buyer{background:var(--crit-bg);color:var(--crit)}
.mand{font-size:.72rem;font-weight:700;color:var(--gate)}.chip{display:inline-block;font:600 .74rem ui-monospace,Menlo,monospace;padding:.05em .4em;border-radius:5px;border:1px solid;cursor:help}
.chip.req{background:var(--req-bg);border-color:var(--req);color:var(--req)}.chip.crit{background:var(--crit-bg);border-color:var(--crit);color:var(--crit)}.chip.gate{background:var(--gate-bg);border-color:var(--gate);color:var(--gate)}
.legend{font-size:.88rem;color:var(--muted)}ul.items{list-style:none;padding:0;margin:.3rem 0}.item{border-left:3px solid var(--line);padding:.35rem .7rem;margin:.45rem 0}.item.gate{border-color:var(--gate)}.item.crit{border-color:var(--crit)}.item.req{border-color:var(--req)}
.muted{color:var(--muted);font-style:italic}.say{margin:.15rem 0}.src{color:var(--muted);font-size:.86rem}.sub2{background:var(--soft);border-radius:10px;padding:10px 14px;margin:.7rem 0}ul.risk li{color:#7a3b00}
ul.choices{list-style:circle;margin:.4rem 0 0}.chip.part{background:var(--soft);border-color:var(--line);color:var(--fg)}details.rules{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 14px}summary{cursor:pointer;font-weight:600}"""
out.write_text(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(title)}</title><style>{CSS}</style></head><body><main>{"".join(H)}</main></body></html>')
print(out, out.stat().st_size, "bytes;", len(items), "items;", len(parts), "parts; left out", len(left), "no response", len(noresp), "whole", len(whole))
