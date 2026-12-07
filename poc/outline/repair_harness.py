import sys, json
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
import outline_trial as T

def mk():
    P = lambda k, t, kind, prop, frm, bw="": {"key": k, "title": t, "kind": kind, "proposed": prop, "from": frm, "limit": "", "criteria": [], "cite": [], "note": "", "buyer_words": bw}
    parts = [P("S1", "Technical response", "section", False, ["P1"], "Answer the scope"),
             P("S2", "Extras", "section", True, []),
             P("S3", "Pricing", "section", False, ["P2"], "see Section 4 for the scope of work"),
             P("S4", "Certification form", "form", False, ["P3"], "complete the form")]
    pl = {f"R{i}": {"places": ["S1"], "status": "", "reason": ""} for i in range(1, 7)}
    pl["R6"]["places"] = ["S1", "S4"]
    info = {f"R{i}": {"heading": "4.2 Scope" if i in (5, 6) else "1 Intro", "text": f"item {i}", "kind": "requirement"} for i in range(1, 7)}
    ra = [{"label": "P4", "name": "Price sheet.xlsx", "parts": ["S3"], "why": "price goes in the sheet"}]
    heads = [{"ref": "H1", "doc_no": 1, "title": "Intro", "page": 1, "units": 1}]
    units = {1: [{"id": "u1", "text": "hello", "section": "Intro"},
                 {"id": "u2", "text": "Pricing is set out in Section 4 and the price \u201csheet\u201d \u2013 Tab 2 \u2013 must be completed.", "section": "Intro"},
                 {"id": "u3", "text": "Sec.: Tab 1 | Title: Cover Letter | Required content: confirms R1", "kind": "table_row", "section": "Intro"}]}
    return T.Draft(parts, [], ra, [], pl, [], [], info, heads, units)

def show(d, call):
    k, t = d.apply(call, 1)
    print(f"  [{k}] {call.get('tool') if isinstance(call, dict) else '-'}: {t if len(t) < 260 else t[:260] + '...'}")

d = mk(); d.refresh()
print("FINDINGS at start:"); [print(" ", f["id"], f["state"], f["what"][:150]) for f in d.findings.values()]
ids = {f["check"]: f["id"] for f in d.findings.values()}
b = lambda tool, **kw: {"tool": tool, "finding": ids.get("K1"), "reason": "because", **kw}
print("\nGENERIC refusals")
for c in [{"tool": "nope"}, "text", {"tool": "no_change"}, {"tool": "no_change", "finding": "K9-zzzzzz", "reason": "x"},
          {"tool": "no_change", "finding": ids["K1"], "reason": " "}, {"tool": "no_change", "finding": ids["K1"], "reason": "x", "extra": 1}]:
    show(d, c)
print("\nmove_part")
show(d, b("move_part", part="S2", after="S2")); show(d, b("move_part", part="S2", after="S9"))
show(d, b("move_part", part="S2", after="S1"))
show(d, b("move_part", part="S2", after="S4"))
print("  order now:", d.keys()); d.refresh()
print("  K1 after move:", d.findings[ids["K1"]]["state"])
print("\nmove_items")
ids3 = ids["K3"]
m = lambda **kw: {"tool": "move_items", "finding": ids3, "reason": "section 4 belongs at S3", "buyer_words": "Pricing is set out in Section 4", **kw}
show(d, m(labels=[], **{"from": "S1", "to": "S3"})); show(d, m(labels=["R5", "R5"], **{"from": "S1", "to": "S3"}))
show(d, m(labels=["R5"], **{"from": "S1", "to": "S1"})); show(d, m(labels=["R5"], **{"from": "S1", "to": "S77"}))
show(d, m(labels=["R5", "R99"], **{"from": "S3", "to": "S4"})); show(d, m(labels=["R6"], **{"from": "S1", "to": "whole"}))
show(d, m(labels=["R5", "R6"], **{"from": "S1", "to": "S3"}))  # S3 is returned as Price sheet.xlsx: refused
show(d, m(labels=["R5"], **{"from": "S1", "to": "S4"}))
d.refresh(); print("  K3 after:", d.findings[ids3]["state"], "| R5/R6 now:", d.placements["R5"]["places"], d.placements["R6"]["places"])
print("\nmerge_parts")
show(d, {"tool": "merge_parts", "finding": ids["K2"], "reason": "r", "keep": "S1", "drop": "S1"})
show(d, {"tool": "merge_parts", "finding": ids["K2"], "reason": "r", "keep": "S1", "drop": "S77"})
print("\nremove_part")
show(d, {"tool": "remove_part", "finding": ids["K2"], "reason": "r", "part": "S1"})
show(d, {"tool": "remove_part", "finding": ids["K2"], "reason": "r", "part": "S2", "items_to": "S2"})
show(d, {"tool": "remove_part", "finding": ids["K2"], "reason": "r", "part": "S2"})
d.refresh(); print("  K2 after:", d.findings[ids["K2"]]["state"])
print("\nadd_part")
a = lambda **kw: {"tool": "add_part", "finding": ids["K4"] if "K4" in ids else ids3, "reason": "r", **kw}
d.findings[ids3]["state"] = "open"
show(d, a(title="pricing", kind="section", after="end")); show(d, a(title="New", kind="video", after="end")); show(d, a(title="New", kind="section", after="S99"))
show(d, a(title="Risk register", kind="table", after="S1")); print("  keys:", d.keys())
print("\nset_returned_as")
s = lambda **kw: {"tool": "set_returned_as", "finding": ids3, "reason": "the buyer says S3 is answered in it", **kw}
show(d, s(file_part="S1", parts=["S3"], name="x", why="y", items_to="S3"))
show(d, s(file_part="S4", parts=[], name="x", why="y", items_to="S3"))
show(d, s(file_part="S4", parts=["S3"], name="Cert.docx", why="y", items_to="S1"))
show(d, s(file_part="S4", parts=["S3"], name="Cert.docx", why="Complete form to answer Pricing", items_to="S3"))
print("  parts:", d.keys(), "returned_as:", [(q["label"], q["name"], q["parts"]) for q in d.returned_as])
print("\nask_customer")
d.findings[ids3]["state"] = "open"
q = lambda **kw: {"tool": "ask_customer", "finding": ids3, "reason": "not settled by the documents", "kind": "part", **kw}
show(d, q(question="Which part answers it?", options=["S1"]))
show(d, q(question="Which part answers it?", options=["S1", "S99"]))
show(d, q(question="Does S1 answer it?", options=["S1", "S3"]))
show(d, q(question="Does Pricing answer it?", options=["S1", "S3"]))
show(d, q(question="Which part answers it", options=["S1", "S3"]))
show(d, q(question="Which part answers it?", options=["S1", "S3"], **{}) | {"kind": "value"})
show(d, q(question="Which?", options=["S1", "S3"]))
show(d, q(question="Which part answers it?", options=["S1", "S3"]))
print("  stored:", json.dumps(d.questions))
print("\nno_change / read_section")
d.findings[ids["K2"]]["state"] = "open"
show(d, {"tool": "no_change", "finding": ids["K2"], "reason": "the part is wanted"}); show(d, {"tool": "no_change", "finding": ids["K2"], "reason": "again"})
show(d, {"tool": "read_section", "heading": "H1"}); show(d, {"tool": "read_section", "heading": "H77"})
print("\nINVARIANT: checks run", d.invariants_checked)
d.parts.append(dict(d.parts[0]))
try: d.check_invariants()
except AssertionError as e: print("  duplicate key ->", e)

print("\n=== second scenario: merge, remove with items, groups, start ===")
d = mk(); d.groups = [{"key": "V1", "title": "Volume 1", "parts": ["S3", "S4"]}]
d.placements["R3"]["places"] = ["S2"]; d.refresh()
fid_ = next(iter(d.findings))
c = lambda tool, **kw: {"tool": tool, "finding": fid_, "reason": "r", **kw}
show(d, c("merge_parts", keep="S1", drop="S3"))
show(d, c("move_part", part="S3", after="S1"))
show(d, c("move_part", part="S4", after="start"))
show(d, c("move_part", part="S3", after="start"))
show(d, c("remove_part", part="S2"))
show(d, c("remove_part", part="S2", items_to="whole"))
print("  R3:", d.placements["R3"]["places"], "keys:", d.keys())
d.placements["R4"]["places"] = ["S4"]
show(d, c("merge_parts", keep="S4", drop="S3"))
print("  P labels S4.from:", d.part("S4")["from"], "| returned_as parts:", [q["parts"] for q in d.returned_as], "| groups:", d.groups)


print("\n\n=== v14: add_place, remove_place, move_items with buyer_words ===")
d = mk(); d.groups = [{"key": "V1", "title": "Volume 1", "parts": ["S3", "S4"]}]
d.placements["R6"]["places"] = ["S1", "S4"]; d.placements["R2"]["places"] = ["S1", "S2"]; d.refresh()
fid2 = next(iter(d.findings))
c = lambda tool, **kw: {"tool": tool, "finding": fid2, "reason": "r", **kw}
def st(): return {k: d.placements[k]["places"] for k in ("R1", "R2", "R5", "R6")}
print("start:", st())
print("add_place refusals")
d.placements["R3"]["places"], d.placements["R3"]["status"] = [], "left out"
d.placements["R7x"] = {"places": ["whole"], "status": "", "reason": ""}
for call in [c("add_place", labels=[], to="S2"), c("add_place", labels=["R1", "R1"], to="S2"), c("add_place", labels=["R1"], to="S99"),
             c("add_place", labels=["R99"], to="S2"), c("add_place", labels=["R3"], to="S2"),
             c("add_place", labels=["R1", "R2"], to="S2"), c("add_place", labels=["R1"], to="whole"), c("add_place", labels=["R7x"], to="S2"),
             c("add_place", labels=["R1"])]:
    show(d, call)
print("  unchanged:", st())
print("add_place good")
show(d, c("add_place", labels=["R1", "R5"], to="S2")); show(d, c("add_place", labels=["R1"], to="V1")); print(" ", st(), "R5", d.placements["R5"]["places"])
print("remove_place refusals")
good = "Pricing is set out in Section 4"
for call in [c("remove_place", labels=["R5"], **{"from": "S1"}, buyer_words=good),   # R5 now at S1 and S2: fine -> but test not-at below
             ]:
    pass
for call in [c("remove_place", labels=["R4"], **{"from": "S1"}, buyer_words=good),               # no other place
             c("remove_place", labels=["R1", "R4"], **{"from": "S1"}, buyer_words=good),           # one has no other place
             c("remove_place", labels=["R2"], **{"from": "S3"}, buyer_words=good),                 # not at from
             c("remove_place", labels=["R2"], **{"from": "S1"}),                                   # no words
             c("remove_place", labels=["R2"], **{"from": "S1"}, buyer_words="the supplier must also deliver tea"),  # not in documents
             c("remove_place", labels=["R2"], **{"from": "S1"}, buyer_words="Section 4"),          # too short
             c("remove_place", labels=["R2"], **{"from": "S1"}, buyer_words="hello Pricing is set out"),  # words from two places joined
             c("remove_place", labels=["R2"], **{"from": "S1"}, buyer_words="Pricing is set out in Section 4 and the price sheet must be completed. Hello")]:  # across units
    show(d, call)
print("  unchanged:", st())
print("remove_place good (curly quotes, en dashes, case in the unit; pipe in a table row)")
show(d, c("remove_place", labels=["R2"], **{"from": "S1"}, buyer_words='PRICING is set out in Section 4 and the price "sheet" - Tab 2 - must be completed'))
print(" ", st(), "| change record:", {k: d.changes[-1].get(k) for k in ("buyer_words", "found_in")})
show(d, c("remove_place", labels=["R5"], **{"from": "S2"}, buyer_words="Title: Cover Letter / Required content"))
print("  change record:", {k: d.changes[-1].get(k) for k in ("buyer_words", "found_in")})
print("move_items: buyer_words")
d.placements["R1"]["places"] = ["S1"]
mv = lambda **kw: c("move_items", labels=["R1"], **{"from": "S1", "to": "S2"}, **kw)
show(d, mv()); show(d, mv(buyer_words="")); show(d, mv(buyer_words="some words that are not there at all")); show(d, mv(buyer_words="too short"))
show(d, mv(buyer_words="Pricing is set out in Section 4")); print("  R1:", d.placements["R1"]["places"], "| record:", d.changes[-1].get("found_in"))
print("move_items into a part returned as a file")
show(d, c("move_items", labels=["R2"], **{"from": "S2", "to": "S3"}, buyer_words=good))
show(d, c("move_items", labels=["R2"], **{"from": "S2", "to": "S3"}))
show(d, c("add_place", labels=["R2"], to="S3")); print("  R2:", d.placements["R2"]["places"])
print("\n=== regression: the Caldera failure by hand ===")
d = mk()
d.parts[0]["buyer_words"] = "Cover letter: confirm the mandatory requirements"
d.placements["R1"]["places"] = ["S1", "S2", "S3"]
d.refresh()
f0 = next(iter(d.findings))
print("item R1 at", d.placements["R1"]["places"])
class RC:  # a fake run_ for review(): V2 answers with the bad entries, V1 with nothing
    def __init__(self): self.n = 0
    async def call(self, step, system, user, purpose):
        if step == "4b-review-V1": return {"same": [], "file_of": []}, ""
        if step == "4b-review-S1":
            return {"findings": [{"label": "R1", "action": "remove", "to": "S2", "why": "S2 covers it better"},
                                 {"label": "R1", "action": "remove", "to": "S2", "why": "S2 covers it better", "buyer_words": "S2 covers it better"},
                                 {"label": "R1", "action": "remove", "to": "", "why": "another part covers it", "buyer_words": ""}]}, ""
        return {"findings": []}, ""
import asyncio
dropped = asyncio.run(T.review(RC(), d))
print("V2 entries dropped:", len(dropped)); [print("  -", x["check"], x["why"][:120]) for x in dropped]
print("findings from V2:", [f["check"] for f in d.findings.values() if f["check"] in ("M3", "M4")])
d.findings[f0]["state"] = "open"
show(d, {"tool": "move_items", "finding": f0, "reason": "S2 covers it better", "labels": ["R1"], "from": "S1", "to": "S2"})
print("item R1 still at", d.placements["R1"]["places"])
