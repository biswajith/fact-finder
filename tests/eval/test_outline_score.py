"""eval/outline_score.py: a stored outline record scored against an answer key, offline. The fixtures are a small hand-made
record (version 2: a main place for each item) and key; `tests/fixtures/outline/`."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml
from ledger_kit import make_bid

from fact_extractor import cli
from fact_extractor.eval import outline_score as oscore
from fact_extractor.outline.stored import store_outline

FIXTURES = Path(__file__).parent.parent / "fixtures" / "outline"


def record() -> dict:
    return json.loads((FIXTURES / "record.json").read_text())


def scored():
    return oscore.run(FIXTURES / "key.yaml", record())


def test_the_draft_before_and_after_are_scored_on_each_measure():
    before, after = scored().results["draft-before"], scored().results["draft-after"]
    assert before.summary == ("parts 3/3 · files 2/2 · extra 0 · order ok · placement 3/4 (75%) · "
                              "open rules asked 0/1 · both 1/2")
    assert after.summary == ("parts 3/3 · files 1/2 · extra 0 · order not · placement 4/4 (100%) · "
                             "open rules asked 1/1 · both 1/2")


def test_an_item_is_right_when_its_main_place_is_a_home_and_other_places_are_mentions():
    before = scored().results["draft-before"].placement
    assert (before.right, before.wrong, before.mentioned) == (3, 1, 1)
    assert dict(before.table["2."].where) == {"overview": 1}  # main place S1; the mention at S2 does not count
    assert scored().results["draft-after"].placement.table["2."].right == 2


def test_the_measures_name_what_went_wrong():
    before, after = scored().results["draft-before"], scored().results["draft-after"]
    assert after.files.not_marked == ["workbook"] and before.files.not_marked == []
    assert after.order.bad_pairs == ["overview -> forms"]
    assert before.extra.proposed_ok == ["S4 Contract terms -> terms"]
    assert before.both.miss == ["G1 (has ['forms'])"]


def test_an_item_under_a_heading_the_key_does_not_cover_is_listed_and_not_scored():
    s = scored()
    assert s.not_in_key == ["R5 (heading 'not known')"]
    assert s.results["draft-before"].placement.scored == 4  # R1, R2, R4 and G1; R3 sits under an open rule


def test_the_report_text_has_a_block_for_each_draft_and_a_summary():
    text = oscore.report_text(scored())
    assert "=== draft-before ===" in text and "=== draft-after ===" in text
    assert "NOT IN THE KEY (not scored; the key needs a rule for them): R5 (heading 'not known')" in text
    assert "4 order pairs 1 of 2 (bad: overview -> forms); proposed before last buyer part: none" in text
    assert "  OPEN 3." in text and "question asked: yes" in text
    assert text.endswith("draft-after   " + scored().results["draft-after"].summary + "\n")


def test_a_key_that_leaves_out_a_prescribed_part_is_refused(tmp_path):
    key = yaml.safe_load((FIXTURES / "key.yaml").read_text())
    key["not_parts"] = []
    path = tmp_path / "key.yaml"
    path.write_text(yaml.safe_dump(key))
    with pytest.raises(oscore.KeyFileError, match=r"KEY ERROR: P label P5 of the run is not in the key"):
        oscore.run(path, record())


def test_a_key_with_a_rule_that_has_no_home_is_refused(tmp_path):
    key = yaml.safe_load((FIXTURES / "key.yaml").read_text())
    key["sections"][0]["home"] = []
    path = tmp_path / "key.yaml"
    path.write_text(yaml.safe_dump(key))
    with pytest.raises(oscore.KeyFileError, match=r"rule '1\.' has no home and is not open"):
        oscore.run(path, record())


def test_a_record_made_before_the_repair_was_kept_is_refused():
    old = record()
    del old["repair"]
    with pytest.raises(oscore.RecordError, match="prescribed.found / repair.before / repair.after"):
        oscore.run(FIXTURES / "key.yaml", old)


def test_the_command_scores_a_record_file(capsys):
    assert cli.main(["eval", "outline", str(FIXTURES / "key.yaml"), "--record", str(FIXTURES / "record.json")]) == 0
    out = capsys.readouterr().out
    assert "draft-after   parts 3/3 · files 1/2" in out


def test_the_command_scores_the_latest_stored_outline_of_a_bid(tmp_path, capsys):
    bid = make_bid(tmp_path, [])
    later = {k: v for k, v in record().items() if k != "id"}
    unscorable = {k: v for k, v in later.items() if k != "repair"}  # the earlier one: scoring it would fail
    store_outline(bid.paths, {**unscorable, "created": "2026-01-01T00:00:00+00:00"})
    store_outline(bid.paths, {**later, "created": "2026-02-01T00:00:00+00:00"})
    assert cli.main(["eval", "outline", str(FIXTURES / "key.yaml"), "--bid", bid.bid_id, "--store", str(tmp_path / "runs")]) == 0
    assert "draft-before  parts 3/3" in capsys.readouterr().out


def test_the_command_says_what_is_wrong_and_exits_1(tmp_path, capsys):
    key = str(FIXTURES / "key.yaml")
    assert cli.main(["eval", "outline", key]) == 1  # neither --record nor --bid
    assert "give one of --record FILE or --bid ID" in capsys.readouterr().err
    assert cli.main(["eval", "outline", key, "--record", str(tmp_path / "none.json")]) == 1
    bid = make_bid(tmp_path, [])
    assert cli.main(["eval", "outline", key, "--bid", bid.bid_id, "--store", str(tmp_path / "runs")]) == 1
    assert "has no stored outline" in capsys.readouterr().err
    shutil.copy(FIXTURES / "record.json", tmp_path / "r.json")
    assert cli.main(["eval", "outline", str(tmp_path / "missing.yaml"), "--record", str(tmp_path / "r.json")]) == 1
