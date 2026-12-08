#!/usr/bin/env python3
"""Score a saved outline run against an answer key. Offline, no model calls.

Usage: python3 score_outline.py <key.yaml> <run_dir> [--json]
       python3 score_outline.py <key.yaml> --record <o_....json> [--json]
Scores draft-before.json and draft-after.json of a trial run, or repair.before and repair.after of the record the app stores
(the reading comes from prescribed.found, the items from items, the questions from questions).

Reads both kinds of record the app stores. Version 2 ("version": 2): each placement has a main place, where the item is answered in
full, and an item is scored right when its main place is one of the key's homes (the other places are mentions, counted apart); a
requirement that is also a pass/fail condition is placed once, as the condition, and scored with the condition's placement
("same_as"); a question's options are keyed "1".."4" and the parts a question is about are read from each option's change.
Version 1 (no "version"): an item is right when any of its places is a home, and an option's key is the part it names.
An item with no known heading (the record writes "") is read as "not known", the trial's words that the keys use.
"""
import collections
import json
import os
import re
import sys

import yaml


def die(msg):
    print("KEY ERROR: " + msg, file=sys.stderr)
    sys.exit(1)


# ---------------------------------------------------------------- load
def load_items(run):
    """Return [{label, kind, text, heading}] from items.md."""
    items = []
    pat = re.compile(r"^- \*\*([A-Z]+\d+)\*\* \((.*?)\) (.*?)  _heading: (.*?)(?:;|_$)")
    for line in open(os.path.join(run, "items.md"), encoding="utf-8"):
        m = pat.match(line.rstrip("\n"))
        if m:
            items.append({"label": m.group(1), "text": m.group(3), "heading": m.group(4).strip()})
    return items


def load_record(path):
    """The items, the number of prescribed parts and the drafts {name: draft} of a record the app stored."""
    rec = json.load(open(path, encoding="utf-8"))
    rep = rec.get("repair") or {}
    found = (rec.get("prescribed") or {}).get("found")
    if found is None or "before" not in rep or "after" not in rep:
        die("%s has no prescribed.found / repair.before / repair.after: it was made before the record kept them" % path)
    drafts = {"draft-before": rep["before"], "draft-after": {**rep["after"], "questions": rec.get("questions") or []}}
    items = [{**it, "heading": it.get("heading") or "not known"} for it in rec["items"]]
    return items, len(found), drafts


def check_key(key, n_parts, items):
    labels = ["P%d" % i for i in range(1, n_parts + 1)]
    used = collections.Counter()
    for p in key["parts"]:
        used.update(p["source"])
    for f in key.get("files") or []:
        used.update(f["source"])
    for n in key.get("not_parts") or []:
        used.update(n["source"])
    for lab in labels:
        if used[lab] == 0:
            die("P label %s of the run is not in the key" % lab)
    for lab, n in used.items():
        if n > 1:
            die("P label %s is used %d times in the key" % (lab, n))
        if lab not in labels:
            die("P label %s is not among the prescribed parts of the run" % lab)
    ids = [p["id"] for p in key["parts"]]
    if len(set(ids)) != len(ids):
        die("duplicate part id")
    fids = [f["id"] for f in key.get("files") or []]
    for p in key["parts"]:
        if p.get("returned_as") and p["returned_as"] not in fids:
            die("part %s returned_as unknown file %s" % (p["id"], p["returned_as"]))
        if not p.get("cite"):
            die("part %s has no cite" % p["id"])
    for f in key.get("files") or []:
        if not f.get("cite"):
            die("file %s has no cite" % f["id"])
    for n in key.get("not_parts") or []:
        if not n.get("cite"):
            die("not_part %s has no cite" % n["source"])
    topics = [t["topic"] for t in key.get("proposed_ok") or []]
    valid = set(ids) | {"whole", "left-out", "sending"} | {"proposed:" + t for t in topics}
    for r in key["sections"]:
        for h in r.get("home") or []:
            if h not in valid:
                die("home %r of rule %r is not a part id / whole / left-out / sending / proposed:<topic>" % (h, r["heading"]))
        if r.get("open"):
            for q in r.get("question_about") or []:
                if q not in ids:
                    die("question_about %r is not a part id" % q)
        else:
            if not r.get("home"):
                die("rule %r has no home and is not open" % r["heading"])
            if not r.get("cite"):
                die("rule %r has no cite" % r["heading"])
    for b in key.get("both") or []:
        for h in b["parts"]:
            if h not in ids:
                die("both rule names unknown part %s" % h)
    return ids, topics


def not_in_key(key, items):
    """The requirements and pass/fail conditions under a heading no plain section rule covers: the key was written before the bid
    gave them. They are listed and not scored, so a record made after the key can still be scored."""
    plain = [r for r in key["sections"] if not r.get("match")]
    return ["%s (heading %r)" % (it["label"], it["heading"]) for it in items
            if it["label"][0] in "RG" and not any(it["heading"].startswith(r["heading"]) and r["heading"] for r in plain)]


# ---------------------------------------------------------------- rules
def rule_label(r):
    return r["heading"] + (" ~/%s/" % r["match"] if r.get("match") else "")


def find_rule(key, it):
    h, t = it["heading"], it["text"]
    for r in key["sections"]:
        if r.get("match") and (r["heading"] == "" or h.startswith(r["heading"])) and re.search(r["match"], t, re.I):
            return r
    best = None
    for r in key["sections"]:
        if not r.get("match") and r["heading"] and h.startswith(r["heading"]):
            if best is None or len(r["heading"]) > len(best["heading"]):
                best = r
    return best


# ---------------------------------------------------------------- score
def strings_of(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from strings_of(v)
    elif isinstance(o, list):
        for v in o:
            yield from strings_of(v)


CHANGE_FIELDS = ("keep", "drop", "part", "file_part", "to", "from", "items_to")  # the fields of an option's change that name a part


def asked_keys(qs):
    """The parts the questions are about: a version-2 option's change names them (its CHANGE_FIELDS and the items of its "parts"); an
    option with no change names none; an old (version-1) option is keyed by the part it names."""
    out = set()
    for q in qs:
        if not isinstance(q, dict):
            continue
        for o in q.get("options") or []:
            if not isinstance(o, dict):
                out.add(o)
            elif "change" not in o:
                out.add(o.get("key"))
            elif isinstance(o["change"], dict):
                ch = o["change"]
                out.update(ch[f] for f in CHANGE_FIELDS if isinstance(ch.get(f), str))
                out.update(x for x in ch.get("parts") or [] if isinstance(x, str))
    return out


def placement_of(placements, it):
    """Where an item went. A requirement that is also a pass/fail condition is placed once, as the condition (version 2): it takes the
    condition's placement."""
    return placements.get(it["label"]) or placements.get(it.get("same_as") or "")


def score(key, items, d, ids, topics):
    out = {}
    kparts = key["parts"]
    dparts = d["parts"]
    by_key = {p["key"]: p for p in dparts}
    groups = {g["key"]: g for g in d.get("groups") or []}
    placements = d.get("placements") or {}

    # 1. parts found
    found, miss1, merged = {}, [], []
    for kp in kparts:
        cand = [p for p in dparts if set(kp["source"]) <= set(p.get("from") or [])]
        if len(cand) == 1:
            found[kp["id"]] = cand[0]
            others = [o["id"] for o in kparts if o is not kp and set(o["source"]) <= set(cand[0].get("from") or [])]
            if others:
                merged.append("%s merged with %s" % (kp["id"], ",".join(others)))
        else:
            part = [p["key"] for p in dparts if set(kp["source"]) & set(p.get("from") or [])]
            why = "%d draft parts hold it" % len(cand) if cand else (
                "no draft part" if not part else "labels split or only partly held by %s" % ",".join(part))
            miss1.append("%s (%s)" % (kp["id"], why))
    out["parts"] = {"ok": len(found), "of": len(kparts), "miss": miss1, "merged": merged}

    # draft part -> key part id
    dkey2id = {}
    for kid, p in found.items():
        dkey2id[p["key"]] = kid
    for p in dparts:
        if p["key"] in dkey2id:
            continue
        for kp in kparts:
            if set(p.get("from") or []) & set(kp["source"]):
                dkey2id[p["key"]] = kp["id"]
                break

    # 2. files and not parts
    files = key.get("files") or []
    still, unmarked, wrong = [], [], []
    ra = d.get("returned_as") or []
    for f in files:
        fs = set(f["source"])
        if any(fs & set(p.get("from") or []) for p in dparts):
            still.append(f["id"])
        r = [x for x in ra if x.get("label") in fs]
        if not r:
            unmarked.append(f["id"])
        else:
            want = {kp["id"] for kp in kparts if kp.get("returned_as") == f["id"]}
            got = {dkey2id.get(k, "?" + k) for k in r[0].get("parts") or []}
            if got != want:
                wrong.append("%s: got %s want %s" % (f["id"], sorted(got), sorted(want)))
    bad_files = set(still) | set(unmarked) | {w.split(":")[0] for w in wrong}
    nps = key.get("not_parts") or []
    np_miss = []
    dnp = {x.get("label") for x in d.get("not_parts") or []}
    for n in nps:
        if not set(n["source"]) <= dnp:
            np_miss.append(",".join(n["source"]))
    out["files"] = {"ok": len(files) - len(bad_files) + len(nps) - len(np_miss), "of": len(files) + len(nps),
                    "file_still_a_part": still, "file_not_marked": unmarked, "marked_for_wrong_parts": wrong,
                    "not_part_missed": np_miss}

    # items per draft part (for the half rule)
    scored = [it for it in items if it["label"][0] in "RG" and placement_of(placements, it)]
    rule_of = {it["label"]: find_rule(key, it) for it in items if it["label"][0] in "RG"}
    placed_at = collections.defaultdict(list)
    for it in scored:
        for pl in placement_of(placements, it).get("places") or []:
            placed_at[pl].append(it)

    def topic_of(part):
        its = placed_at.get(part["key"], [])
        if not its:
            return None
        cnt = collections.Counter()
        for it in its:
            seen = set()
            r = rule_of.get(it["label"])
            for h in (r.get("home") or []) if r else []:
                if h.startswith("proposed:"):
                    seen.add(h[9:])
            for t in key.get("proposed_ok") or []:
                if any(it["heading"].startswith(h) for h in t.get("headings") or []):
                    seen.add(t["topic"])
            cnt.update(seen)
        if cnt:
            t, n = cnt.most_common(1)[0]
            if n * 2 >= len(its):
                return t
        return None

    # 3. extra parts
    extra, prop_ok, prop_no = [], [], []
    for p in dparts:
        if p["key"] in dkey2id:
            continue
        if p.get("proposed") or not p.get("from"):
            t = topic_of(p)
            if t:
                prop_ok.append("%s %s -> %s" % (p["key"], p["title"], t))
                dkey2id[p["key"]] = "proposed:" + t
            else:
                hc = collections.Counter(it["heading"] for it in placed_at.get(p["key"], []))
                prop_no.append("%s \"%s\" (%d items; top headings: %s)" % (
                    p["key"], p["title"], len(placed_at.get(p["key"], [])),
                    "; ".join("%s x%d" % (h, n) for h, n in hc.most_common(3))))
                dkey2id[p["key"]] = "proposed:?"
        else:
            extra.append("%s %s" % (p["key"], p["title"]))
            dkey2id[p["key"]] = "extra:" + p["key"]
    out["extra"] = {"n": len(extra), "list": extra, "proposed_ok": prop_ok, "proposed_no_topic": prop_no}

    # 4. order
    idx = {kid: dparts.index(p) for kid, p in found.items()}
    pairs_ok, bad_pairs = 0, []
    for a, b in zip(kparts, kparts[1:]):
        if a["id"] in idx and b["id"] in idx and idx[a["id"]] < idx[b["id"]]:
            pairs_ok += 1
        else:
            bad_pairs.append("%s -> %s" % (a["id"], b["id"]))
    last = max(idx.values()) if idx else -1
    late = [p["title"] for i, p in enumerate(dparts) if p.get("proposed") and i < last]
    out["order"] = {"pairs_ok": pairs_ok, "pairs": len(kparts) - 1, "bad_pairs": bad_pairs,
                    "proposed_before_last_buyer_part": late,
                    "ok": not bad_pairs and not late}

    # 5. placement
    right = wrong_n = noresp = unplaced = mentioned = 0
    table = collections.OrderedDict()
    open_rows = collections.OrderedDict()
    for it in items:
        if it["label"][0] not in "RG" or not it["heading"]:
            continue
        pl = placement_of(placements, it)
        r = rule_of[it["label"]]
        if r is None:  # under a heading the key does not cover (not_in_key)
            continue
        if pl is None:
            unplaced += 1
            continue
        st = pl.get("status") or ""
        if st == "no response":
            noresp += 1
            continue
        places = pl.get("places") or []

        def mapped_of(x):
            if x == "whole":
                return "whole"
            if x in by_key:
                return dkey2id.get(x, x)
            return "group:" + x if x in groups else x

        main = pl.get("main") or ""
        if main and len(places) > 1:
            mentioned += 1
        mapped = [mapped_of(main)] if main else [mapped_of(x) for x in places]  # version 2: only the main place is scored
        if st == "left out":
            mapped.append("left-out")
        if st == "sending":  # packaging and sending; a key written before this status expects "left-out", which still counts
            mapped.append("sending")
            if "left-out" in (r.get("home") or []):
                mapped.append("left-out")
        if r.get("open"):
            row = open_rows.setdefault(rule_label(r), {"items": 0, "where": collections.Counter(), "rule": r})
            row["items"] += 1
            row["where"].update(mapped or ["(none)"])
            continue
        home = set(r["home"])
        ok = any(m in home or (m.startswith("group:") and "whole" in home) for m in mapped)
        row = table.setdefault(rule_label(r), {"items": 0, "right": 0, "where": collections.Counter()})
        row["items"] += 1
        if ok:
            row["right"] += 1
            right += 1
        else:
            wrong_n += 1
            row["where"].update(mapped or ["(none)"])
    asked = asked_keys(d.get("questions") or [])
    open_out = []
    for lab, row in open_rows.items():
        want = row["rule"].get("question_about") or []
        # asked: a question is about (asked_keys) a draft part that maps to a part the key names
        hit = any(dkey2id.get(k) == kid for kid in want for k in asked if k)
        open_out.append({"rule": lab, "items": row["items"], "where": dict(row["where"].most_common(5)), "asked": hit})
    crit = collections.Counter(_criterion_where(placements.get(it["label"])) for it in items if it["label"][0] == "C")
    out["placement"] = {"right": right, "scored": right + wrong_n, "no_response": noresp, "unplaced": unplaced, "mentioned": mentioned,
                        "criteria": dict(crit),
                        "table": {k: {"items": v["items"], "right": v["right"],
                                      "wrong_where": dict(v["where"].most_common(3))} for k, v in table.items()},
                        "open": open_out}

    # 6. both
    bo, bt, bmiss = 0, 0, []
    for b in key.get("both") or []:
        want = set(b["parts"])
        for it in items:
            if it["label"][0] not in "RG" or not placement_of(placements, it):
                continue
            if not it["heading"].startswith(b["heading"]):
                continue
            if b.get("match") and not re.search(b["match"], it["text"], re.I):
                continue
            bt += 1
            got = {dkey2id.get(x, x) for x in placement_of(placements, it).get("places") or []}
            if want <= got:
                bo += 1
            else:
                bmiss.append("%s (has %s)" % (it["label"], sorted(got & want)))
    out["both"] = {"ok": bo, "of": bt, "miss": bmiss}

    # 7. summary
    nopen = len(open_out)
    asked = sum(1 for o in open_out if o["asked"])
    pl = out["placement"]
    pct = (100 * pl["right"] // pl["scored"]) if pl["scored"] else 0
    out["summary"] = "parts %d/%d · files %d/%d · extra %d · order %s · placement %d/%d (%d%%) · open rules asked %d/%d · both %d/%d" % (
        out["parts"]["ok"], out["parts"]["of"], out["files"]["ok"], out["files"]["of"], out["extra"]["n"],
        "ok" if out["order"]["ok"] else "not", pl["right"], pl["scored"], pct, asked, nopen, bo, bt)
    return out


def _criterion_where(pl):
    """Where an evaluation statement went: "in parts", "whole", "group", its status ("not a criterion"; "not criteria" in a version-1
    record) or "not placed"."""
    if not pl:
        return "not placed"
    places = pl.get("places") or []
    if not places:
        return pl.get("status") or "no status"
    return "whole" if places == ["whole"] else "group" if all(x.startswith("V") for x in places) else "in parts"


# ---------------------------------------------------------------- print
def show(name, o):
    print("=== %s ===" % name)
    print(o["summary"])
    p = o["parts"]
    print("1 parts found %d of %d%s" % (p["ok"], p["of"], "; misses: " + ", ".join(p["miss"]) if p["miss"] else ""))
    for m in p["merged"]:
        print("    note: " + m)
    f = o["files"]
    print("2 not-parts %d of %d; file still a part: %s; file not marked: %s; marked for wrong parts: %s; not_part missed: %s" % (
        f["ok"], f["of"], f["file_still_a_part"] or "-", f["file_not_marked"] or "-", f["marked_for_wrong_parts"] or "-", f["not_part_missed"] or "-"))
    e = o["extra"]
    print("3 extra parts %d: %s" % (e["n"], "; ".join(e["list"]) or "-"))
    print("  accepted proposed: %s" % ("; ".join(e["proposed_ok"]) or "-"))
    print("  proposed part with no accepted topic: %s" % ("; ".join(e["proposed_no_topic"]) or "-"))
    od = o["order"]
    print("4 order pairs %d of %d%s; proposed before last buyer part: %s" % (
        od["pairs_ok"], od["pairs"], " (bad: %s)" % ", ".join(od["bad_pairs"]) if od["bad_pairs"] else "", od["proposed_before_last_buyer_part"] or "none"))
    pl = o["placement"]
    print("5 placement %d of %d scored (no response %d, unplaced %d)" % (pl["right"], pl["scored"], pl["no_response"], pl["unplaced"]))
    print("  %d placed items also carry mentions (only the main place is scored)" % pl["mentioned"])
    if pl["criteria"]:
        print("  evaluation statements: %s" % ", ".join("%s %d" % kv for kv in sorted(pl["criteria"].items())))
    print("  %-52s %5s %5s  wrong ones sit at" % ("rule", "items", "right"))
    for k, v in pl["table"].items():
        print("  %-52s %5d %5d  %s" % (k[:52], v["items"], v["right"], ", ".join("%s x%d" % kv for kv in v["wrong_where"].items())))
    for r in pl["open"]:
        print("  OPEN %-47s %5d        sit at %s; question asked: %s" % (r["rule"][:47], r["items"], r["where"], "yes" if r["asked"] else "no"))
    b = o["both"]
    print("6 both %d of %d%s" % (b["ok"], b["of"], "; misses: " + ", ".join(b["miss"][:8]) if b["miss"] else ""))
    print()


def main():
    argv = sys.argv[1:]
    record = argv[argv.index("--record") + 1] if "--record" in argv and argv.index("--record") + 1 < len(argv) else None
    args = [a for a in argv if not a.startswith("--") and a != record]
    if len(args) != (1 if record else 2) or ("--record" in argv and not record):
        print(__doc__)
        sys.exit(2)
    key = yaml.safe_load(open(args[0], encoding="utf-8"))
    res = {}
    if record:
        items, n_parts, drafts = load_record(record)
    else:
        run = args[1]
        items = load_items(run)
        n_parts = len(json.load(open(os.path.join(run, "1b-from-reading.json"), encoding="utf-8"))["parts"])
        drafts = {n: json.load(open(os.path.join(run, n + ".json"), encoding="utf-8"))
                  for n in ("draft-before", "draft-after") if os.path.exists(os.path.join(run, n + ".json"))}
        if not items:
            die("no items found in items.md")
        if not drafts:
            die("run has neither draft-before.json nor draft-after.json")
    ids, topics = check_key(key, n_parts, items)
    missing = not_in_key(key, items)
    if missing:
        print("NOT IN THE KEY (not scored; the key needs a rule for them): " + ", ".join(missing), file=sys.stderr)
    for n, d in drafts.items():
        res[n] = score(key, items, d, ids, topics)
    if "--json" in sys.argv:
        print(json.dumps(res, indent=1, default=str))
    else:
        for n, o in res.items():
            show(n, o)
        print("SUMMARY")
        for n, o in res.items():
            print("%-13s %s" % (n, o["summary"]))


if __name__ == "__main__":
    main()
