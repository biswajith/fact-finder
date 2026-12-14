"""The CHECK call on a stored reading (eval/check_eval.py, `fact-extractor eval check`): offline with --list, and once on a scripted client."""

import json

import pytest
from conftest import ScriptedClient

from fact_extractor import cli
from fact_extractor.eval import check_eval
from fact_extractor.store import unit_rows

ANSWER = "Q|The due date is given twice|Due March 3, 2027|p1.3|Due March 5, 2027|p3.2|\nEND|1\n"


@pytest.fixture
def reading(tmp_path, doc):
    folder = tmp_path / "res_1"
    folder.mkdir()
    (folder / "units.json").write_text(json.dumps(unit_rows(doc)), encoding="utf-8")
    (folder / "meta.json").write_text(json.dumps({"deal_id": "d", "doc_id": doc.doc_id, "playbook": "rfp@1", "pages": doc.pages}), encoding="utf-8")
    old = {"category": "Q", "text": "Dates differ", "origin": "CHECK", "status": "valid", "citations": [{"id": "p1.3"}, {"id": "p3.2"}]}
    (folder / "facts.json").write_text(json.dumps([{"category": "D", "text": "x", "citations": []}, old]), encoding="utf-8")
    return folder


def test_list_builds_the_prompt_and_shows_the_old_answer_with_no_model_call(reading, capsys):
    assert cli.main(["eval", "check", str(reading), "--list"]) == 0
    out = capsys.readouterr().out
    assert "playbook rfp@1" in out and "CHECK prompt: system" in out and "effort medium, at most 8000 output tokens" in out
    assert "The reading's own Q facts (1):" in out and "Dates differ  [CHECK, valid] units p1.3, p3.2" in out


def test_a_folder_that_is_not_a_reading_is_refused(tmp_path, capsys):
    assert cli.main(["eval", "check", str(tmp_path), "--list"]) == 1
    assert "units.json" in capsys.readouterr().err


async def test_run_asks_check_once_and_shows_each_side_with_its_units(reading):
    client = ScriptedClient(lambda req: ANSWER)
    out = await check_eval.run(check_eval.load(reading), client)
    assert len(client.requests) == 1 and client.requests[0].effort == "medium" and client.requests[0].max_output_tokens == 8000
    assert "1. The due date is given twice" in out and "side 2: Due March 5, 2027" in out
    assert "p3.2 (page 2): Proposals are due March 5, 2027." in out and "problem:" not in out
    assert "Dates differ  [CHECK, valid]" in out
