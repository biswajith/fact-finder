"""The compliance matrix reference sets (evals/matrix) hold together: every target, block and citation is one the file
defines, and IDs are unique. The units themselves are checked against a reading when the set is built."""

import json
import re
from pathlib import Path

import pytest

SETS = sorted((Path(__file__).parents[2] / "evals" / "matrix").glob("*.json"))
PLACES = {"whole", "whole:V1"}
OUTSIDE = {"submission", "before-submission", "acknowledge"}
KINDS = {"instructions", "scope", "evaluation", "buyer form", "return form", "contract", "rules", "schedule", "background"}
PRIORITIES = {"mandatory", "desirable", ""}


def cites(ref):
    for r in ref["requirements"] + ref["outside"]:
        yield from r["cites"]
    for b in ref["blocks"]:
        yield from b["start"]
        if b["target_cite"]:
            yield b["target_cite"]
    for c in ref["conflicts"]:
        yield from c["cites"]
    yield from (o["cite"] for o in ref["outline"])


@pytest.mark.parametrize("path", SETS, ids=[p.stem for p in SETS])
def test_a_reference_set_holds_together(path):
    ref = json.loads(path.read_text())
    parts = {o["id"] for o in ref["outline"]}
    labels = [b["label"] for b in ref["blocks"]]
    assert len(parts) == len(ref["outline"]) and len(set(labels)) == len(labels)
    ids = [r["id"] for r in ref["requirements"] + ref["outside"]]
    assert len(set(ids)) == len(ids)
    form_ids = [r["form_id"] for r in ref["requirements"] if r.get("form_id")]
    assert len(set(form_ids)) == len(form_ids), "a form row is one requirement"
    for b in ref["blocks"]:
        assert b["kind"] in KINDS and set(b["target"]) <= parts | PLACES, b["label"]
    for r in ref["requirements"]:
        assert r["block"] in labels and r["priority"] in PRIORITIES and r["cites"] and r["targets"], r["id"]
        for t in r["targets"]:
            assert t["to"] in parts | PLACES, (r["id"], t)
            assert t["from"] in ("block", "judgement") or re.fullmatch(r"\w+:p[\w.]+", t["from"]), (r["id"], t)
    for r in ref["outside"]:
        assert r["block"] in labels and r["why"] and {t["to"] for t in r["targets"]} <= OUTSIDE, r["id"]
    for c in cites(ref):
        doc, _, unit = c["at"].partition(":")
        assert doc in ref["documents"] and unit and c["quote"], c
    for c in ref["combined"]:
        assert set(c["parts"]) <= parts
