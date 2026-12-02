"""Write a bid's matrix answers from the reference itself, in place of the model, then score it. No model call.

What it measures: how far the code gets when BLOCKS, CROSSWALK and PLACE answer exactly as the reference does. Every
miss it reports is the code's (the rows made from facts, the precedence of places), not the model's: the ceiling for the
model's runs. It writes `answers/matrix.json` directly, so a change to a prompt cannot change it. The blocks go through
the BLOCKS parser, as the model's would. Run it on a copy of the runs folder:

    OPENAI_API_KEY= python evals/matrix/oracle.py <runs folder> <bid> evals/matrix/caldera.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fact_extractor.bid.manifest import Bid
from fact_extractor.eval.matrix_score import documents_of, part_map, report, resolve, score, unit_refs
from fact_extractor.ledger import Ledger
from fact_extractor.llm import Scripted
from fact_extractor.matrix import MatrixService
from fact_extractor.matrix import blocks as blocks_step
from fact_extractor.matrix.model import ROW_KINDS
from fact_extractor.matrix.service import lineage, needs_row_place
from fact_extractor.store import write_json

OUTSIDE = ("submission", "before-submission", "acknowledge")


def _part(o: dict) -> tuple[str, str]:
    """A reference outline part as the buyer names it: its volume and its label."""
    volume, _, rest = o["label"].partition(", ")
    return (volume, rest) if rest else (o["label"], o["title"])


def _blocks_answer(ref: dict, key: str) -> str:
    """The BLOCK and PART lines the reference gives for one document, as BLOCKS would write them."""
    out = [f"BLOCK | {b['start'][0]['at'].split(':', 1)[1]} | {b['label']} | {b['kind']}"
           for b in ref["blocks"] if b["doc"] == key]
    for o in ref["outline"]:
        doc, uid = o["cite"]["at"].split(":", 1)
        if doc == key:
            volume, label = _part(o)
            out.append(f"PART | {volume} | {label} | {o['title']} | {o['limit'] or '-'} | {uid}")
    return "\n".join(out)


def _targets(raw: list[str], mapping: dict, parts: list) -> list[str]:
    got = [resolve(t, mapping, parts) for t in raw if t not in OUTSIDE]
    return got or ["none"]


def write_answers(bid: Bid, ref: dict, docs: dict[str, int]) -> None:
    svc = MatrixService(Scripted())
    manifest = {d.doc_id: d for d in bid.manifest().documents}
    stored: dict = {"docs": {}}
    for key, no in docs.items():
        doc = bid.document(no)
        units = svc._units(bid, doc)
        ans = blocks_step.parse(_blocks_answer(ref, key), units, doc_no=no, lineage=lineage(manifest, doc))
        stored["docs"][str(no)] = {"doc_id": doc.doc_id, "result": doc.result, "blocks": [b.to_json() for b in ans.blocks],
                                   "parts": [p.to_json() for p in ans.parts], "problems": ans.problems, "error": None}
    write_json(bid.paths.matrix, stored)
    _, _, _, blocks, parts, _ = svc._read(bid)
    mapping = part_map(ref["outline"], parts, docs)
    by_label = {b["label"]: b for b in ref["blocks"]}
    placed = {}
    for b in blocks:
        r = by_label.get(b.label)
        if r is not None and b.kind in ROW_KINDS:
            cite = next(iter(unit_refs([r["target_cite"]], docs)), "") if r["target_cite"] else ""
            placed[b.key] = {"targets": _targets(r["target"], mapping, parts), "status": "cited" if cite else "suggested",
                             "cite": cite}
    stored["crosswalk"] = {"places": placed, "input": svc._cross_input(blocks, parts), "error": None}
    write_json(bid.paths.matrix, stored)
    stored["places"] = {"rows": _row_places(svc.view(Ledger(bid)), ref, docs, mapping=mapping, parts=parts), "error": None}
    write_json(bid.paths.matrix, stored)


def _row_places(view, ref: dict, docs: dict[str, int], *, mapping: dict, parts: list) -> dict:
    """The reference's own place for each row its block does not place, found by form ID or by a shared unit."""
    blocks = {b.block.key: b.block for b in view.blocks}
    by_form = {r["form_id"]: r for r in ref["requirements"] if r.get("form_id")}
    out = {}
    for row in [*view.rows, *view.outside, *view.unplaced]:
        if not needs_row_place(row, blocks.get(row.block)):
            continue
        r = by_form.get(row.ref) or next((r for r in ref["requirements"]
                                          if unit_refs(r["cites"], docs) & set(row.units)), None)
        if r is not None:
            own = [t["to"] for t in r["targets"] if t["from"] != "block"] or [t["to"] for t in r["targets"]]
            out[row.key] = {"targets": _targets(own, mapping, parts)}
    return out


def main(runs: str, bid_id: str, ref_path: str) -> None:
    ref = json.loads(Path(ref_path).read_text())
    from fact_extractor.store import Layout

    bid = Bid(Layout(Path(runs)), bid_id)
    docs = documents_of(ref, {d.doc_id: d.no for d in bid.manifest().documents})
    write_answers(bid, ref, docs)
    view = MatrixService(Scripted()).view(Ledger(bid))
    print(report(score(view, ref, docs), ref))


if __name__ == "__main__":
    main(*sys.argv[1:4])
