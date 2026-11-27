#!/usr/bin/env bash
# Plants a second reading of the RFP: the stored facts with ten codes changed, every one on a fact whose votes were split.
source "$(dirname "$0")/../lib.sh"
fresh_copy K10
mkdir -p "$S/a" "$S/b"
cp "$(ls "$RUNS"/_docs/RFP*/*/facts.json)" "$S/a/facts.json"
py - "$S/a/facts.json" "$S/b/facts.json" <<'PY'
import json
import sys

facts = json.load(open(sys.argv[1], encoding="utf-8"))
changed = 0
for f in facts:
    codes = [v for v in f.get("votes", []) if v not in ("=", "-", "?")]
    other = next((v for v in codes if v != f["category"]), None)
    if changed < 10 and f.get("agreement") == "2/3" and other and "+" not in other:
        f["votes"] = [other, other, f["category"]]
        f["category"] = other
        changed += 1
assert changed == 10, changed
json.dump(facts, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False)
PY
ready
echo "The two readings: $S/a/facts.json and $S/b/facts.json"
