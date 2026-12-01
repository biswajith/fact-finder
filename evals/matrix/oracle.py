"""Draft a bid's matrix with the reference's own answers in place of the model, then score it. No model call.

What it measures: how far the design gets when BLOCKS, CROSSWALK and PLACE answer exactly as the reference does. Every
miss it reports is a miss of the code (the rows made from facts, the checks), not of the model: the ceiling for the
model's runs. Run it on a copy of the runs folder, since it writes the bid's answers/matrix.json:

    OPENAI_API_KEY= python evals/matrix/oracle.py <runs folder> <bid> evals/matrix/caldera.json
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
from pathlib import Path

from fact_extractor.bid.manifest import Bid
from fact_extractor.eval.matrix_score import documents_of, report, score
from fact_extractor.ledger import Ledger
from fact_extractor.matrix import MatrixService
from fact_extractor.matrix import blocks as blocks_step
from fact_extractor.matrix import crosswalk, places
from fact_extractor.store import Layout


def _part(o: dict) -> tuple[str, str]:
    """A reference outline part as the buyer would name it: its volume and its label."""
    label = o["label"]
    volume, _, rest = label.partition(", ")
    return (volume, rest) if rest else (label, o["title"])


class Oracle:
    def __init__(self, ref: dict, docs: dict[str, int]) -> None:
        self.ref, self.docs = ref, docs
        self.no_to_key = {n: k for k, n in docs.items()}
        self.part_key = {o["id"]: " / ".join(_part(o)) for o in ref["outline"]}

    async def ask(self, system: str, user: str, purpose: str = "") -> str:
        if system == blocks_step.SYSTEM:
            return self._blocks(int(purpose.rsplit("d", 1)[1]))
        if system == crosswalk.SYSTEM:
            return self._crosswalk(user)
        if system == places.SYSTEM:
            return self._places(user)
        raise ValueError(purpose)

    def _blocks(self, no: int) -> str:
        key = self.no_to_key[no]
        out = [f"BLOCK | {b['start'][0]['at'].split(':', 1)[1]} | {b['label']} | {b['kind']}"
               for b in self.ref["blocks"] if b["doc"] == key]
        for o in self.ref["outline"]:
            doc, uid = o["cite"]["at"].split(":", 1)
            if doc == key:
                volume, label = _part(o)
                out.append(f"PART | {volume} | {label} | {o['title']} | {o['limit'] or '-'} | {uid}")
        return "\n".join(out)

    def _codes(self, user: str) -> dict[str, str]:
        """Our places to the codes in the message: P<n> by part key, W<n> by volume."""
        out = {}
        keys = sorted(self.part_key.values(), key=len, reverse=True)
        for line in user.split("\n\nBLOCKS")[0].splitlines()[1:]:
            code, _, rest = line.partition(": ")
            key = next((k for k in keys if rest.startswith(f"{k}: ") or rest == k), rest) if code.startswith("P") else rest
            out[key] = code
        return out

    def _code(self, target: str, codes: dict[str, str]) -> str | None:
        if target in self.part_key:
            return codes.get(self.part_key[target])
        if target == "whole":
            return "ALL"
        if target.startswith("whole:V"):
            return codes.get(f"the whole of Volume {target.removeprefix('whole:V')}")
        return "NONE" if target in ("submission", "before-submission", "acknowledge") else None

    def _crosswalk(self, user: str) -> str:
        codes = self._codes(user)
        labels = {b["label"]: b for b in self.ref["blocks"]}
        out = []
        for line in user.split("\n\nBLOCKS\n")[1].split("\n\nTEXT")[0].splitlines():
            code, _, rest = line.partition(": ")
            b = next((b for lab, b in labels.items() if f" | {lab} ({b['kind']}):" in f" {rest}"), None)
            if b is None:
                continue
            got = [c for c in (self._code(t, codes) for t in b["target"]) if c] or ["NONE"]
            cite = b["target_cite"]
            unit = f"d{self.docs[cite['at'].split(':')[0]]}:{cite['at'].split(':', 1)[1]}" if cite else "-"
            out.append(f"{code} | {'; '.join(got)} | {unit}")
        return "\n".join(out)

    def _places(self, user: str) -> str:
        codes = self._codes(user)
        by_form = {r["form_id"]: r for r in self.ref["requirements"] if r.get("form_id")}
        out = []
        for line in user.split("\nROWS\n")[1].splitlines():
            m = re.match(r"(R\d+): ([^:]+):", line)
            r = by_form.get(m.group(2)) if m else None
            if m and r:
                got = [c for c in (self._code(t["to"], codes) for t in r["targets"] if t["from"] != "block") if c]
                if got:
                    out.append(f"{m.group(1)} | {'; '.join(got)}")
        return "\n".join(out)


async def main(runs: str, bid_id: str, ref_path: str) -> None:
    ref = json.loads(Path(ref_path).read_text())
    bid = Bid(Layout(Path(runs)), bid_id)
    docs = documents_of(ref, {d.doc_id: d.no for d in bid.manifest().documents})
    ledger = Ledger(bid)
    svc = MatrixService(Oracle(ref, docs))  # type: ignore[arg-type]
    await svc.draft(ledger, fresh=True)
    print(report(score(svc.view(ledger), ref, docs), ref))


if __name__ == "__main__":
    asyncio.run(main(*sys.argv[1:4]))
