"""Scoring a run against a reference list by source ID (score.py)."""

from fact_extractor.eval import score as score_mod
from fact_extractor.eval.score import Item, score


def test_score_by_source_id():
    def rec(cat, *ids, also=None):
        return {"category": cat, "also": also, "citations": [{"id": i} for i in ids]}

    gold = [
        Item("R", "a", ["p1.1"], []), Item("S", "b", ["p1.2"], [], alt=["R"]), Item("D", "c", ["p1.3"], []),
        Item("G", "d", ["p1.4", "p1.5"], []), Item("Q", "e", ["p2.1", "p2.2"], []),
    ]
    records = [rec("R", "p1.1"), rec("R", "p1.2"), rec("X", "p1.3", also="D"), rec("C", "p1.5"), rec("Q", "p2.2", "p9.9")]
    s = score(gold, records)
    assert s["gold"] == 5 and s["recall"] == 0.8 and s["recall_same_code"] == 0.8
    assert [m["id"] for m in s["missed"]] == ["p1.4"]  # only the main ID counts
    assert s["by_category"]["S"]["same_code"] == 1 and s["by_category"]["D"]["same_code"] == 1
    assert score(gold, []) ["recall"] == 0.0


def test_read_lines_reads_alternate_codes_and_flags(tmp_path):
    from fact_extractor.eval.score import read_lines

    p = tmp_path / "gold.txt"
    p.write_text("G/C/R|Bidder must not be on the Iran Prohibited Entities List|p42.1|Mandatory, see sample\nEND|1\nQ|Two dates|[p1.3], p3.2|\n")
    gold = read_lines(str(p))
    assert (gold[0].category, gold[0].alt, gold[0].ids, gold[0].flags) == ("G", ["C", "R"], ["p42.1"], ["mandatory"])
    assert gold[0].same_code(Item("R", "x", [], [])) and not gold[0].same_code(Item("D", "x", [], []))
    assert (gold[1].category, gold[1].ids, gold[1].flags) == ("Q", ["p1.3", "p3.2"], []) and len(gold) == 2


def test_the_stored_durham_run_scores_the_same_with_origin_as_with_source_call():
    """Recall by source ID reads only `category`, `also` and `citations`, so the rename `source_call` -> `origin`
    changes nothing: the Durham run of the golden fixtures scores 0.971 (0.866 under the same code) either way."""
    import json
    from pathlib import Path

    here = Path(__file__).resolve().parents[1]
    run = here / "fixtures/golden/runs/RFP24_0031_for_Oracle_ERP_Implementation_Partner_-_Addendum_1/run_2026_11_24_2ceda9"
    gold = score_mod.read_lines(str(here.parent / "poc/durham/gold/gold_draft.txt"))
    facts = json.loads((run / "facts.json").read_text(encoding="utf-8"))
    renamed = [{**{k: v for k, v in f.items() if k != "source_call"}, "origin": f["source_call"]} for f in facts]
    got = score(gold, facts)
    assert (got["gold"], got["recall"], got["recall_same_code"], got["units_used"]) == (238, 0.971, 0.866, 415)
    assert score(gold, renamed) == got
