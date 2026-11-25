"""Stored results (results.py), found again by the file's content and the pipeline version."""

import json

from conftest import ScriptedClient
from kit import FAST, doc, run, scripted  # noqa: F401

from fact_extractor import results
from fact_extractor.extract import VERSION
from fact_extractor.tagging import to_tagged_document


async def test_result_is_stored_and_found_by_pdf_content(doc, tmp_path):
    pdf = tmp_path / "rfp.pdf"
    pdf.write_bytes(b"%PDF-1.4 same bytes")
    store = results.ResultStore(tmp_path / "runs")
    sha = results.pdf_hash(pdf)
    assert store.find(sha, VERSION, doc.doc_id) is None
    res = await run(doc, scripted(), run_id="run_a")
    saved = store.save(pdf, sha, VERSION, res, res.labels, source_name="rfp.pdf")
    assert sorted(p.name for p in saved.folder.iterdir()) == ["facts.json", "labels.json", "meta.json", "report.json", "source.pdf"]
    found = store.find(sha, VERSION, doc.doc_id)
    assert found.folder == saved.folder and found.facts() == json.loads(json.dumps(res.facts))
    # Another PDF, another pipeline version or another doc ID is another result.
    assert store.find(results.pdf_hash(b"other"), VERSION, doc.doc_id) is None
    assert store.find(sha, "x-0", doc.doc_id) is None and store.find(sha, VERSION, "x") is None
    assert store.latest(sha, doc.doc_id).folder == saved.folder


async def test_find_is_per_playbook(doc, tmp_path):
    store = results.ResultStore(tmp_path / "runs")
    sha = results.pdf_hash(b"pdf bytes")
    res = await run(doc, scripted(), run_id="run_a")
    saved = store.save(b"pdf bytes", sha, VERSION, res, res.labels, source_name="Bid.PDF", units=to_tagged_document(doc))
    assert saved.meta["playbook"] == "rfp@1" and saved.meta["source_file"] == "source.pdf"
    assert saved.meta["source_name"] == "Bid.PDF"
    assert store.find(sha, VERSION, doc.doc_id, "rfp@1").folder == saved.folder
    assert store.find(sha, VERSION, doc.doc_id, "deal-notes@1") is None
    assert store.find(sha, VERSION, doc.doc_id, "change-addendum@1") is None


async def test_a_non_pdf_source_is_stored_under_its_own_extension_and_units_round_trip(doc, tmp_path):
    store = results.ResultStore(tmp_path / "runs")
    res = await run(doc, scripted(), run_id="run_a")
    saved = store.save(b"{}", "abc", VERSION, res, playbook="call-transcript@1", source_name="call.gong.json", units=to_tagged_document(doc))
    assert saved.meta["source_file"] == "source.json" and (saved.folder / "source.json").read_bytes() == b"{}"
    assert not (saved.folder / "source.pdf").exists()
    back = results.load_document(saved.folder, doc.doc_id)
    old = to_tagged_document(doc)
    assert back.tagged_text == old.tagged_text == doc.text and back.anchors == old.anchors and back.page_count == old.page_count == doc.pages


def test_cli_shows_the_stored_result_without_a_model_call(tmp_path, monkeypatch, capsys):
    import fact_extractor.llm as llm
    from fact_extractor import cli
    from test_web_runs import make_pdf

    pdf = make_pdf(tmp_path / "rfp.pdf")
    made = []

    class Fake(ScriptedClient):
        def __init__(self, model=None):
            super().__init__(scripted({"p1.1": "R"}, {}, "END|0\n", "END|0\n").handler)
            made.append(self)

    monkeypatch.setattr(llm, "OpenAIClient", Fake)
    monkeypatch.chdir(tmp_path)
    args = ["extract", str(pdf), "--deal-id", "d", "--out", str(tmp_path / "facts.json")]
    assert cli.main(args) == 0
    first = json.loads((tmp_path / "facts.json").read_text())
    assert len(made) == 1 and made[0].requests and "stored in" in capsys.readouterr().err
    assert cli.main(args) == 0  # same PDF again: the stored result, no client made
    assert len(made) == 1 and "No model call" in capsys.readouterr().err
    assert json.loads((tmp_path / "facts.json").read_text()) == first
    assert cli.main(args + ["--refresh"]) == 0
    assert len(made) == 2 and "facts the same" in capsys.readouterr().err
