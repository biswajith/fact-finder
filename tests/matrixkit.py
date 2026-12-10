"""The compliance matrix's test bid: the RFP, a scripted model for the matrix's three steps, and the bid read with it.
Shared by the matrix, chat and eval tests."""

from __future__ import annotations

import json

from bidkit import fact, new_bid, put, read
from conftest import ScriptedClient

from fact_extractor.domain.units import Unit
from fact_extractor.llm import Scripted
from fact_extractor.matrix import blocks, crosswalk, places

RFP = b"""# 1. Introduction

The city seeks a fleet tracking service for its vehicles.

# 2. Proposal Format

Proposals must contain the sections below.

| Section | Title | Page limit |
| --- | --- | --- |
| 1 | Technical Approach | 10 pages |
| 2 | Pricing | 2 pages |

Use 11-point type throughout.

Section 1 must answer every requirement in Section 3.

# 3. Requirements

The system must report each vehicle's position every 30 seconds.

T-1: GPS tracking of every vehicle.

# 4. Requirement Form

| ID | Requirement | Priority |
| --- | --- | --- |
| T-1 | Provide GPS tracking | Mandatory |
| T-2 | Provide driver scoring | Desirable |

# 5. Terms

The contractor shall carry liability insurance of one million dollars.

# 6. Questions

Send questions to the buyer by May 1.
"""


def answers(anchors: dict[str, Unit]):
    """A scripted model for the three steps, from the units of the read RFP."""
    by_text = {u.text: i for i, u in anchors.items()}

    def at(start: str) -> str:
        return next(i for t, i in by_text.items() if t.startswith(start))

    def answer(system: str, user: str) -> str:
        if system == blocks.SYSTEM:
            heads = ["1. Introduction|background", "2. Proposal Format|instructions", "3. Requirements|scope",
                     "4. Requirement Form|buyer form", "5. Terms|contract", "6. Questions|rules"]
            lines = [f"BLOCK | d1:{at(h.split('|')[0])} | {h.split('|')[0]} | {h.split('|')[1]}" for h in heads]
            lines += [f"PART | - | Section 1 | Technical Approach | 10 pages | {at('Section: 1')}",
                      f"PART | - | Section 2 | Pricing | 2 pages | {at('Section: 2')}"]
            return "\n".join(lines)
        if system == crosswalk.SYSTEM:
            codes = {ln.split(": ", 1)[1].split(" | ")[1].split(" (")[0]: ln.split(":")[0]
                     for ln in user.splitlines() if ln[:1] == "B" and ln[1:2].isdigit()}
            fmt = codes["2. Proposal Format"]
            return (f"{codes['3. Requirements']} | P1 | d1:{at('Section 1 must')}\n{codes['4. Requirement Form']} | P1 | -\n"
                    f"{codes['5. Terms']} | P1 | -\n{fmt} | ALL | d1:{at('Use 11-point')}\n")
        if system == places.SYSTEM:
            rows = [ln.split(":")[0] for ln in user.splitlines() if ln.startswith("R") and ":" in ln]
            return "\n".join(f"{r} | P2" for r in rows if r[1:].isdigit())
        raise AssertionError(system[:40])
    return answer


async def read_bid(tmp_path):
    """The test RFP read offline, with four buyer facts, and a scripted model for the matrix's three steps."""
    bid = new_bid(tmp_path)
    d = put(bid, RFP, "RFP.md", playbook="rfp", issue_date="2026-07-01")
    stored = await read(bid, d.no, ScriptedClient(lambda req: "END|0\n"))
    anchors = {str(k): u for k, u in stored.tagged().anchors.items()}
    facts = [fact(d.no, d.doc_id, next(i for i, u in anchors.items() if u.text.startswith(t)), t, c)
             for t, c in [("The system must report", "R"), ("Use 11-point", "S"), ("Send questions", "S"),
                          ("The contractor shall", "C")]]
    bid.paths.facts.parent.mkdir(parents=True, exist_ok=True)
    bid.paths.facts.write_text(json.dumps(facts))
    return bid, Scripted(completions=answers(anchors))
