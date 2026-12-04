"""Where a set of chat session logs spent its seconds and dollars, by kind of model call. No model call.

    uv run python poc/chatspeed/shares.py 'runs/_speed/base-*/logs/*/s_*.jsonl'
"""

from __future__ import annotations

import collections
import glob
import json
import sys

sec: collections.Counter[str] = collections.Counter()
usd: collections.Counter[str] = collections.Counter()
n: collections.Counter[str] = collections.Counter()
out: collections.Counter[str] = collections.Counter()
wall = tool = 0.0
for pattern in sys.argv[1:]:
    for path in glob.glob(pattern):
        for line in open(path, encoding="utf-8"):
            e = json.loads(line)
            if e.get("event") == "llm_call":
                names = [c["name"] for c in e.get("tool_calls", [])]
                group = e["purpose"]
                if group == "plan_explore":
                    group = "explore: propose_plan" if "propose_plan" in names else "explore: lookups"
                elif group == "loop":
                    group = ("loop: tick only" if names and all(x == "update_plan" for x in names)
                             else "loop: draft" if not names else "loop: tools")
                sec[group] += e["seconds"]
                usd[group] += e.get("cost_usd", 0)
                n[group] += 1
                out[group] += e.get("output_tokens") or 0
            elif e.get("event") == "tool":
                tool += e["seconds"]
            elif e.get("event") == "turn_end":
                wall += e["totals"]["seconds"]
total_s, total_usd = sum(sec.values()), sum(usd.values())
print(f"wall {wall:.0f}s, model calls {total_s:.0f}s, tools {tool:.0f}s, ${total_usd:.4f}")
for g in sorted(sec, key=lambda g: -sec[g]):
    print(f"{g:22} n={n[g]:3} {sec[g]:6.1f}s {100 * sec[g] / wall:5.1f}% of wall  ${usd[g]:.4f} {100 * usd[g] / total_usd:5.1f}%  output tokens {out[g]}")
