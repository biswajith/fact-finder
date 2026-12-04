"""Free analyses over session logs: tool seconds, refused plan calls, trailing tick rounds, drafts."""
import collections
import glob
import json
import statistics
import sys

paths = []
for root in sys.argv[1:]:
    paths += glob.glob(root, recursive=True)
tools = collections.defaultdict(list)
first_search = []
later_search = []
refused = collections.Counter()
plan_calls = collections.Counter()
turns = 0
tick_only = 0
tick_only_s = 0.0
executed = 0
drafts = 0
draft_s = 0.0
fast = 0
single_search_rounds = 0
explore_rounds = 0
for p in paths:
    seen_search = False
    by_turn = collections.defaultdict(list)
    for line in open(p):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if "turn_id" not in e:
            continue
        by_turn[e["turn_id"]].append(e)
    for tid, evs in by_turn.items():
        turns += 1
        loops = [e for e in evs if e["event"] == "llm_call" and e["purpose"] == "loop"]
        if loops:
            executed += 1
        for e in evs:
            if e["event"] == "tool":
                tools[e["name"]].append(e["seconds"])
                if e["name"] == "search":
                    (later_search if seen_search else first_search).append(e["seconds"])
                    seen_search = True
                if e["name"] in ("propose_plan", "update_plan"):
                    plan_calls[e["name"]] += 1
                    if not e["ok"]:
                        refused[e["name"] + ": " + e["summary"][:70]] += 1
            if e["event"] == "llm_call" and e["purpose"] == "loop":
                names = [c["name"] for c in e.get("tool_calls", [])]
                if names and all(n == "update_plan" for n in names):
                    tick_only += 1
                    tick_only_s += e["seconds"]
                if not names and e.get("text_chars", 0) > 0:
                    drafts += 1
                    draft_s += e["seconds"]
            if e["event"] == "llm_call" and e["purpose"] == "plan_explore":
                names = [c["name"] for c in e.get("tool_calls", [])]
                if names and "propose_plan" not in names:
                    explore_rounds += 1
                    if len(names) == 1:
                        single_search_rounds += 1
            if e["event"] == "assistant_message" and "answered from the lookups" in str((e.get("planning") or {}).get("note")):
                fast += 1
print(f"{len(paths)} sessions, {turns} turns, {executed} with loop rounds, {fast} answered from the lookups")
print(f"tick-only loop rounds: {tick_only} ({tick_only_s:.1f}s);  drafts (text, no tools): {drafts} ({draft_s:.1f}s)")
print(f"explore lookup rounds: {explore_rounds}, of which a single tool call: {single_search_rounds}")
print("plan tool calls:", dict(plan_calls))
for k, v in refused.most_common():
    print(f"  refused {v:3}  {k}")
print(f"first search of a session: n={len(first_search)} median {statistics.median(first_search):.3f}s max {max(first_search):.2f};  later: n={len(later_search)} median {statistics.median(later_search):.3f}s p90 {sorted(later_search)[int(len(later_search) * .9)]:.3f}")
for k, v in sorted(tools.items(), key=lambda kv: -sum(kv[1])):
    print(f"  {k:22} n={len(v):4} median {statistics.median(v):.3f}s  total {sum(v):.1f}s")
