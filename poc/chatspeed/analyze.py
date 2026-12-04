"""Per-turn and per-purpose breakdown of chat session logs. Usage: analyze.py <dir-or-jsonl>... [--turns]"""
import collections
import json
import statistics
import sys
from pathlib import Path


def events(p):
    for line in Path(p).read_text().splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict) and "event" in e and "turn_id" in e:
            yield e


def files(args):
    for a in args:
        p = Path(a)
        if p.is_dir():
            yield from sorted(p.rglob("s_*.jsonl"))
        else:
            yield p


def label(e):
    p = e.get("purpose")
    r = e.get("round")
    if p == "plan_explore":
        names = [c["name"] for c in e.get("tool_calls", [])]
        return f"explore r{r}" + ("(propose)" if "propose_plan" in names else "")
    if p == "loop":
        return f"loop r{r}"
    return p


show_turns = "--turns" in sys.argv
args = [a for a in sys.argv[1:] if not a.startswith("--")]
bycase = collections.defaultdict(list)
for f in files(args):
    case = f.parent.name.rsplit(".", 1)[0] if "logs" in str(f) else f.stem
    turns = collections.OrderedDict()
    for e in events(f):
        t = turns.setdefault(e["turn_id"], {"calls": [], "user": "", "end": None, "tools": [], "fb": None, "out": 0, "note": ""})
        if e["event"] == "user_message":
            t["user"] = e["text"]
        elif e["event"] == "llm_call":
            t["calls"].append(e)
        elif e["event"] == "tool":
            t["tools"].append(e)
        elif e["event"] == "feedback":
            t["fb"] = e.get("call")
        elif e["event"] == "turn_end":
            t["end"] = e["totals"]
        elif e["event"] == "assistant_message":
            t["out"] = len(e.get("text") or "")
            t["note"] = str((e.get("planning") or {}).get("note") or "")
    bycase[case].append((f, turns))

grand = {"calls": 0, "usd": 0.0}
for case, convs in bycase.items():
    print(f"\n=== {case}  ({len(convs)} conversations)")
    agg = collections.defaultdict(list)
    for f, turns in convs:
        tot = {"calls": 0, "sec": 0.0, "usd": 0.0, "llm_sec": 0.0, "tool_sec": 0.0}
        seq = []
        for tid, t in turns.items():
            if not t["end"]:
                continue
            tot["calls"] += t["end"].get("llm_calls", 0) + t["end"].get("decisions_calls", 0)
            tot["sec"] += t["end"].get("seconds", 0)
            tot["usd"] += t["end"].get("cost_usd", 0)
            tot["llm_sec"] += t["end"].get("llm_seconds", 0) + t["end"].get("decisions_seconds", 0)
            tot["tool_sec"] += sum(x.get("seconds", 0) for x in t["tools"])
            if show_turns:
                seq.append(f"turn: {t['user'][:60]!r} reply {t['out']} chars; note={t['note']!r}; tools: {[x['name'] for x in t['tools']]}")
            if t["fb"]:
                agg["judge"].append((t["fb"].get("seconds", 0), t["fb"].get("cost_usd", 0), t["fb"].get("input_tokens", 0), 0, 0))
                seq.append(f"judge {t['fb'].get('seconds', 0):.1f}s")
            for c in t["calls"]:
                lb = label(c)
                agg[lb].append((c["seconds"], c.get("cost_usd", 0), c.get("input_tokens") or 0, c.get("cached_tokens") or 0, c.get("output_tokens") or 0))
                seq.append(f"{lb} {c['seconds']:.1f}s in{c.get('input_tokens')}/c{c.get('cached_tokens')}/out{c.get('output_tokens')} ft{c.get('first_token_seconds', '-')} {[x['name'] for x in c.get('tool_calls', [])]}")
        for k, v in tot.items():
            agg["_" + k].append(v)
        grand["calls"] += tot["calls"]
        grand["usd"] += tot["usd"]
        print(f"  {f.parent.name}: calls {tot['calls']:.0f}, {tot['sec']:.1f}s (model {tot['llm_sec']:.1f}s, tools {tot['tool_sec']:.1f}s), ${tot['usd']:.5f}")
        if show_turns:
            for s in seq:
                print("      ", s)
    n = len(convs)

    def med(k):
        return statistics.median(agg[k]) if agg[k] else 0

    print(f"  MEDIAN calls {med('_calls'):.0f} (min {min(agg['_calls']):.0f} max {max(agg['_calls']):.0f})  seconds {med('_sec'):.1f} (min {min(agg['_sec']):.1f} max {max(agg['_sec']):.1f})  ${med('_usd'):.5f}")
    print(f"  {'purpose':22}{'n/conv':>7}{'sec/conv':>9}{'$/conv':>10}{'in':>8}{'cached':>8}{'out':>7}")
    for k, v in agg.items():
        if k.startswith("_"):
            continue
        print(f"  {k:22}{len(v) / n:>7.2f}{sum(x[0] for x in v) / n:>9.2f}{sum(x[1] for x in v) / n:>10.5f}{sum(x[2] for x in v) / n:>8.0f}{sum(x[3] for x in v) / n:>8.0f}{sum(x[4] for x in v) / n:>7.0f}")
print(f"\nGRAND TOTAL: {grand['calls']:.0f} model calls, ${grand['usd']:.4f}")
