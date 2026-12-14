"""The command line: each subcommand parses, and runs once, scripted (no key, no model call)."""

import dataclasses
import json
import os

import pytest
from bidkit import NOTES, label_handler, pdf
from conftest import ScriptedClient
from ledger_kit import MORE, cite, fact, make_bid
from matrixkit import read_bid

from fact_extractor import cli, playbooks
from fact_extractor.ledger import Ledger
from fact_extractor.matrix import MatrixService
from fact_extractor.settings import Settings


def run(*argv):
    return cli.main([str(a) for a in argv])


def test_load_env(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text('# comment\nFX_A=one\nexport FX_B="two words"\nFX_C=from-file\n\n')
    monkeypatch.delenv("FX_A", raising=False)
    monkeypatch.delenv("FX_B", raising=False)
    monkeypatch.setenv("FX_C", "from-shell")
    cli.load_env(str(env))
    assert os.environ["FX_A"] == "one"
    assert os.environ["FX_B"] == "two words"
    assert os.environ["FX_C"] == "from-shell"  # real environment wins
    monkeypatch.delenv("FX_A")
    monkeypatch.delenv("FX_B")
    cli.load_env(str(tmp_path / "missing"))  # no file is fine


@pytest.mark.parametrize("argv, command", [
    (["tag", "f.pdf"], cli.run_tag), (["anchors", "f.pdf", "--doc-id", "d"], cli.run_anchors),
    (["extract", "f.pdf", "--deal-id", "d", "--votes", "1", "--refresh"], cli.run_extract),
    (["web", "--port", "9", "--reload"], cli.run_web),
    (["bid", "create", "Name", "--deal-id", "d"], cli.run_bid_create), (["bid", "add", "b", "x.md", "y.md", "--yes"], cli.run_bid_add),
    (["bid", "speakers", "b", "1", "Dana=buyer"], cli.run_bid_speakers), (["bid", "show", "b"], cli.run_bid_show),
    (["bid", "run", "b", "--votes", "3"], cli.run_bid_run), (["cards", "run", "--bid", "b", "--runs", "r"], cli.run_cards_run),
    (["eval", "score", "g.txt", "--facts", "f.json"], cli.run_eval_score), (["eval", "bid", "b", "key.json"], cli.run_eval_bid),
    (["eval", "chat", "cases.yaml", "--list", "--only", "a,b"], cli.run_eval_chat),
    (["eval", "conflicts", "cases.yaml", "--list", "--only", "a", "--out", "o"], cli.run_eval_conflicts),
    (["eval", "cards", "cases.yaml", "--list", "--only", "a", "--out", "o"], cli.run_eval_cards),
    (["eval", "home", "cases.yaml", "--list", "--only", "a", "--out", "o"], cli.run_eval_home),
    (["eval", "stability", "a.json", "b.json"], cli.run_eval_stability),
    (["eval", "check", "res_1", "--list", "--out", "o"], cli.run_eval_check),
])
def test_each_subcommand_parses_to_its_function(argv, command):
    assert cli.build_parser().parse_args(argv).run is command


def test_tag_and_anchors_print_what_the_model_reads(tmp_path, capsys):
    f = tmp_path / "doc.md"
    f.write_text("# Deal notes\n\nTheir budget is 90,000 dollars.\n")
    assert run("tag", f) == 0
    out = capsys.readouterr().out
    assert "[p1." in out and "90,000" in out
    assert run("anchors", f, "--doc-id", "notes") == 0
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert rows and rows[0]["doc_id"] == "notes" and {"id", "text", "page"} <= set(rows[0])


def test_a_bid_from_the_command_line(tmp_path, capsys, monkeypatch):
    store = ["--store", str(tmp_path / "runs")]
    assert run("bid", "create", "Ulster", "--deal-id", "d1", *store) == 0
    assert capsys.readouterr().out.strip() == "ulster"
    notes = tmp_path / "deal.md"
    notes.write_bytes(NOTES)
    assert run("bid", "add", "ulster", notes, *store) == 0
    out = capsys.readouterr().out
    assert "(suggested by rules: rfp)" in out and "not confirmed; use --yes" in out
    assert run("bid", "add", "ulster", tmp_path / "missing.md", *store) == 1
    assert "missing.md" in capsys.readouterr().err
    assert run("bid", "add", "nope", notes, *store) == 1
    assert run("bid", "show", "ulster", *store) == 0
    assert "Ulster (ulster), deal d1" in capsys.readouterr().out
    assert run("bid", "show", "nope", *store) == 1
    assert run("bid", "run", "ulster", *store) == 0  # nothing confirmed and no key: it builds from what is stored (nothing)
    assert "0 facts in the bid's list" in capsys.readouterr().out


def test_bid_add_says_who_suggested_the_type(tmp_path, capsys, monkeypatch):
    from fact_extractor.extract import classify

    store = ["--store", str(tmp_path / "runs")]
    run("bid", "create", "Ulster", *store)
    real = classify.by_rules
    monkeypatch.setattr(classify, "by_rules", lambda name, data: {**real(name, data), "by": "model"})
    other = tmp_path / "other.md"
    other.write_text("# Other\n\nExported 2026-06-02.\n")
    assert run("bid", "add", "ulster", other, "--yes", "--store", str(tmp_path / "runs")) == 0
    assert "(suggested by the model: rfp)" in capsys.readouterr().out


def test_a_call_gets_its_sides_from_the_command_line(tmp_path, capsys, monkeypatch):
    from bidkit import CALL, add_call, new_bid

    import asyncio

    bid = new_bid(tmp_path / "runs", "Ulster")
    asyncio.run(add_call(bid, CALL))
    store = ["--store", str(tmp_path / "runs")]
    assert run("bid", "speakers", "ulster", 1, *store) == 0
    assert "not confirmed" in capsys.readouterr().out
    assert run("bid", "speakers", "ulster", 1, "Dana Pike=buyer", "Tom Okafor=ours", *store) == 0
    out = capsys.readouterr().out
    assert "Dana Pike: buyer" in out and "Tom Okafor: ours" in out and "speakers confirmed" in out
    assert run("bid", "speakers", "ulster", 9, *store) == 1


def test_extract_reads_one_file_as_a_bid_of_one_document(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(cli.providers, "reader", lambda settings, model=None: ScriptedClient(label_handler({"budget": "R", "Chase": "S"})))
    f = tmp_path / "RFP.pdf"
    f.write_bytes(pdf("Their budget is 90,000 dollars.", "Chase the reference."))
    store, out = str(tmp_path / "runs"), tmp_path / "facts.json"
    assert run("extract", f, "--deal-id", "d", "--store", store, "--out", out, "--votes", "1", "--no-xref", "--no-check") == 0
    facts = json.loads(out.read_text())
    assert {x["category"] for x in facts} == {"R", "S"}
    assert "stored in" in capsys.readouterr().err
    monkeypatch.setattr(cli.providers, "reader", lambda settings, model=None: pytest.fail("a model call"))
    assert run("extract", f, "--deal-id", "d", "--store", store, "--out", out, "--votes", "1") == 0  # the stored result is shown
    assert "No model call" in capsys.readouterr().err
    made = []
    monkeypatch.setattr(cli.providers, "reader", lambda settings, model=None: made.append(1) or ScriptedClient(label_handler({"budget": "R", "Chase": "S"})))
    assert run("extract", f, "--deal-id", "d", "--store", store, "--out", out, "--votes", "1", "--no-xref", "--no-check", "--refresh") == 0
    err = capsys.readouterr().err  # --refresh extracts again and says how the new result compares with the stored one
    assert len(made) == 1 and "No model call" not in err and "facts the same" in err
    assert (tmp_path / "runs" / "_bids" / "rfp" / "build" / "facts.json").is_file()  # the bid of one document


def test_extract_finds_the_stored_result_under_the_playbooks_own_key(tmp_path, capsys, monkeypatch):
    real = playbooks.load
    bumped = lambda name: dataclasses.replace(real(name), version=2)  # noqa: E731
    monkeypatch.setattr(playbooks, "load", bumped)
    monkeypatch.setattr(cli, "load_playbook", bumped)
    monkeypatch.setattr(cli.providers, "reader", lambda settings, model=None: ScriptedClient(label_handler({"budget": "R", "Chase": "S"})))
    f = tmp_path / "RFP.pdf"
    f.write_bytes(pdf("Their budget is 90,000 dollars.", "Chase the reference."))
    store, out = str(tmp_path / "runs"), tmp_path / "facts.json"
    assert run("extract", f, "--deal-id", "d", "--store", store, "--out", out, "--votes", "1", "--no-xref", "--no-check") == 0
    capsys.readouterr()
    monkeypatch.setattr(cli.providers, "reader", lambda settings, model=None: pytest.fail("a model call"))
    assert run("extract", f, "--deal-id", "d", "--store", store, "--out", out, "--votes", "1") == 0
    assert "No model call" in capsys.readouterr().err


def test_eval_score_and_stability(tmp_path, capsys):
    gold = tmp_path / "gold.txt"
    gold.write_text("B|The buyer|p1.1|\nD|Due date|p1.2|\n")
    facts = tmp_path / "facts.json"
    facts.write_text(json.dumps([
        {"fact_id": "f1", "category": "B", "citations": [{"id": "p1.1"}]}, {"fact_id": "f2", "category": "R", "citations": [{"id": "p1.2"}]}]))
    assert run("eval", "score", gold, "--facts", facts, "--json", tmp_path / "s.json") == 0
    out = capsys.readouterr().out
    assert "recall 1.0, under the reference code 0.5" in out
    assert json.loads((tmp_path / "s.json").read_text())["gold"] == 2
    assert run("eval", "stability", facts, facts) == 0
    assert "agreement 1.0" in capsys.readouterr().out


def test_eval_bid_scores_the_key(tmp_path, capsys):
    bid = make_bid(tmp_path, MORE)
    key = tmp_path / "key.json"
    key.write_text(json.dumps({"sides": {}}))
    store = ["--store", str(tmp_path / "runs")]
    assert run("eval", "bid", bid.bid_id, key, *store) == 0
    assert "sides: 0 of 0" in capsys.readouterr().out
    key.write_text("{")
    assert run("eval", "bid", bid.bid_id, key, *store) == 1
    assert run("eval", "bid", "nope", key, *store) == 1


async def test_eval_matrix_scores_a_stored_matrix(tmp_path, capsys):
    bid, model = await read_bid(tmp_path)
    ledger = Ledger(bid)
    await MatrixService(model).draft(ledger)
    asked = len(model.asked)
    rows = {r.ref: r for r in MatrixService(model).view(ledger).rows}
    doc = bid.manifest().documents[0].doc_id

    def requirement(ref):
        return {"id": ref, "block": "4. Requirement Form", "text": rows[ref].text,
                "cites": [{"at": "rfp:" + rows[ref].units[0].partition(":")[2], "quote": ""}], "targets": [{"to": "Section 1"}]}

    reference = tmp_path / "reference.json"
    reference.write_text(json.dumps({"documents": {"rfp": doc}, "requirements": [requirement("T-1"), requirement("T-2")]}))
    assert run("eval", "matrix", bid.bid_id, reference, "--store", tmp_path) == 0
    assert "Requirements: 2 of 2 have a row in the matrix" in capsys.readouterr().out
    assert len(model.asked) == asked  # scoring asks no model

    reference.write_text(json.dumps({"documents": {"rfp": "Other"}, "requirements": []}))
    assert run("eval", "matrix", bid.bid_id, reference, "--store", tmp_path) == 1
    assert "names documents the bid does not have: Other" in capsys.readouterr().err
    reference.write_text("[")
    assert run("eval", "matrix", bid.bid_id, reference, "--store", tmp_path) == 1
    assert run("eval", "matrix", "nope", reference, "--store", tmp_path) == 1
    assert run("eval", "matrix", bid.bid_id, tmp_path / "none.json", "--store", tmp_path) == 1


def test_eval_chat_lists_cases_and_needs_a_key_to_run(tmp_path, capsys, monkeypatch):
    make_bid(tmp_path, MORE, name="b1")
    cases = tmp_path / "cases.yaml"
    cases.write_text("bid: b1\ncases:\n  - id: c1\n    kind: lookup\n    say: Who is the buyer?\n    expect: {answer: [County]}\n")
    store = ["--store", str(tmp_path / "runs")]
    code = run("eval", "chat", cases, "--list", *store)
    assert code == 0 and "1 cases for bid b1" in capsys.readouterr().out
    assert run("eval", "chat", cases, *store) == 1
    assert "OPENAI_API_KEY is not set" in capsys.readouterr().err
    assert run("eval", "chat", tmp_path / "none.yaml", "--list", *store) == 2


def test_eval_conflicts_lists_cases_and_needs_a_key_to_run(tmp_path, capsys, monkeypatch):
    make_bid(tmp_path, MORE, name="b1")
    cases = tmp_path / "cases.yaml"
    cases.write_text("bid: b1\ncases:\n  - {id: c1, kind: own_words, conflict: 'd:9', text: Use March 5}\n")
    store = ["--store", str(tmp_path / "runs")]
    assert run("eval", "conflicts", cases, "--list", *store) == 2  # the conflict is not on the bid
    assert "UNRESOLVED: no conflict d:9" in capsys.readouterr().out
    assert run("eval", "conflicts", cases, *store) == 1
    assert "OPENAI_API_KEY is not set" in capsys.readouterr().err
    assert run("eval", "conflicts", tmp_path / "none.yaml", "--list", *store) == 2
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(cli, "load_env", lambda: None)
    assert run("eval", "conflicts", cases, *store) == 2  # refuses before any model call
    assert "1 of 1 cases cannot be run" in capsys.readouterr().err


def test_eval_cards_lists_cases_and_needs_a_key_to_run(tmp_path, capsys, monkeypatch):
    make_bid(tmp_path, MORE, name="b1")
    cases = tmp_path / "cases.yaml"
    cases.write_text("bid: b1\ncases:\n  - {id: c1, kind: buyer, card: buyer, expect: {cites: [f_zzz]}}\n")
    store = ["--store", str(tmp_path / "runs")]
    assert run("eval", "cards", cases, "--list", *store) == 2  # the fact is not on the bid
    assert "UNRESOLVED: no fact f_zzz" in capsys.readouterr().out
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(cli, "load_env", lambda: None)
    assert run("eval", "cards", cases, *store) == 2  # refuses before any model call
    assert "1 of 1 cases cannot be run" in capsys.readouterr().err
    monkeypatch.setenv("OPENAI_API_KEY", "")
    cases.write_text("bid: b1\ncases:\n  - {id: c1, kind: buyer, card: buyer, expect: {cites: [f_b1]}}\n")
    assert run("eval", "cards", cases, "--list", *store) == 0
    assert "1 cases for bid b1" in capsys.readouterr().out
    assert run("eval", "cards", cases, *store) == 1
    assert "OPENAI_API_KEY is not set" in capsys.readouterr().err
    assert run("eval", "cards", tmp_path / "none.yaml", "--list", *store) == 2


def test_eval_home_lists_cases_and_needs_a_key_to_run(tmp_path, capsys, monkeypatch):
    make_bid(tmp_path, MORE, name="b1")
    cases = tmp_path / "cases.yaml"
    cases.write_text("bids: [b1, gone]\ncases:\n  - {id: c1, kind: portfolio, say: What is due}\n")
    store = ["--store", str(tmp_path / "runs")]
    assert run("eval", "home", cases, "--list", *store) == 2  # the store has no bid `gone`
    assert "UNRESOLVED: no bid gone in the store" in capsys.readouterr().out
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(cli, "load_env", lambda: None)
    assert run("eval", "home", cases, *store) == 2  # refuses before any model call
    assert "no bid gone" in capsys.readouterr().err
    monkeypatch.setenv("OPENAI_API_KEY", "")
    cases.write_text("bids: [b1]\ncases:\n  - {id: c1, kind: portfolio, say: What is due}\n")
    assert run("eval", "home", cases, "--list", *store) == 0
    assert "1 cases for bids b1" in capsys.readouterr().out
    assert run("eval", "home", cases, *store) == 1
    assert "OPENAI_API_KEY is not set" in capsys.readouterr().err
    assert run("eval", "home", tmp_path / "none.yaml", "--list", *store) == 2


def test_eval_chat_list_shows_every_case_and_fails_when_some_cannot_be_resolved(tmp_path, capsys, monkeypatch):
    make_bid(tmp_path, MORE, name="b1")
    cases = tmp_path / "cases.yaml"
    cases.write_text("bid: b1\ncases:\n"
                     "  - {id: gone-one, kind: change, say: x, expect: {edits: [{doc: 1, text: no such words}]}}\n"
                     "  - {id: fine, kind: lookup, say: 'Who?', expect: {answer: [County]}}\n"
                     "  - {id: gone-two, kind: change, say: y, expect: {deletes: [{doc: 9, text: also none}]}}\n")
    store = ["--store", str(tmp_path / "runs")]
    assert run("eval", "chat", cases, "--list", *store) == 2
    out = capsys.readouterr().out
    assert "2 cannot be resolved" in out and "fine" in out
    assert "gone-one" in out and "gone-two" in out and out.count("UNRESOLVED") == 2 and "0 facts of document 1" in out
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(cli, "load_env", lambda: None)
    assert run("eval", "chat", cases, *store) == 2  # refuses before any model call, naming every case it cannot run
    err = capsys.readouterr().err
    assert "2 of 3 cases cannot be resolved" in err and "gone-one" in err and "gone-two" in err


def test_web_serves_on_this_machine_with_the_chosen_folder(tmp_path, monkeypatch, capsys):
    import fact_extractor.api.serve as serving

    seen = {}
    monkeypatch.setattr(serving, "serve", lambda settings, port, *, reload=False: seen.update(root=settings.runs_dir, port=port, reload=reload))
    assert run("web", "--runs", tmp_path / "r", "--port", 8123, "--reload") == 0
    assert seen == {"root": tmp_path / "r", "port": 8123, "reload": True}
    assert "http://127.0.0.1:8123" in capsys.readouterr().out
    assert os.environ["FACT_EXTRACTOR_RUNS"] == str(tmp_path / "r")
    monkeypatch.delenv("FACT_EXTRACTOR_RUNS")


def test_web_reports_a_missing_extra(monkeypatch, capsys):
    import importlib.util

    real = importlib.util.find_spec
    monkeypatch.setattr(importlib.util, "find_spec", lambda name, *a: None if name == "uvicorn" else real(name, *a))
    assert run("web") == 1
    assert "uv sync --extra web" in capsys.readouterr().err


def test_settings_default_the_runs_folder():
    assert cli._store(cli.build_parser().parse_args(["bid", "show", "b"]), Settings()).name == "runs"


def test_cards_run_writes_the_cards_inline_and_a_second_run_writes_none(tmp_path, capsys, monkeypatch):
    from cardkit import CardChat, agent_of

    from fact_extractor.summaries import card_results

    bid = make_bid(tmp_path, MORE)
    model = CardChat()
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setattr(cli, "_card_agent", lambda settings: agent_of(model))
    assert run("cards", "run", "--bid", "b1", "--runs", tmp_path / "runs") == 0
    out = capsys.readouterr()
    lines = out.out.splitlines()
    assert lines[0] == "buyer: done, $0.0000" and lines[-1] == "8 cards written, $0.0000" and len(lines) == 9
    assert "card bid=b1 card=buyer reason=after_read state=done" in out.err  # each write is logged to stderr
    assert sorted(card_results.read_all(bid)) == sorted(c.id for c in card_results.cards_of(bid) if c.runs)
    calls = len(model.chat_calls)
    assert run("cards", "run", "--bid", "b1", "--runs", tmp_path / "runs") == 0
    assert capsys.readouterr().out == "0 cards written, $0.0000\n" and len(model.chat_calls) == calls  # fresh cards are left alone


def test_cards_run_needs_the_bid_and_a_key(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    make_bid(tmp_path, MORE)
    assert run("cards", "run", "--bid", "nope", "--runs", tmp_path / "runs") == 1
    assert "no bid named 'nope'" in capsys.readouterr().err
    assert run("cards", "run", "--bid", "b1", "--runs", tmp_path / "runs") == 1
    assert "OPENAI_API_KEY is not set" in capsys.readouterr().err


def test_bid_run_reports_a_failed_document_and_exits_1(tmp_path, capsys, monkeypatch):
    from fact_extractor.api import reading
    from fact_extractor.llm import ModelUnavailable

    make_bid(tmp_path, MORE, name="b1")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(cli, "load_env", lambda: None)
    seen = []

    async def fake_read(bid, ledger, models, *, opts, decisions):
        seen.append(opts)
        return 3, ["d1 read"]

    monkeypatch.setattr(reading, "read_bid", fake_read)
    store = ["--store", str(tmp_path / "runs")]
    assert run("bid", "run", "b1", "--votes", "3", "--model", "m-chosen", *store) == 1
    out, err = capsys.readouterr()
    assert "d1 read: failed" in err and "3 facts in the bid's list" in out
    [opts] = seen
    assert (opts.votes, opts.model) == (3, "m-chosen") and opts.on_step is not None

    async def ok(bid, ledger, models, *, opts, decisions):
        return 5, []

    monkeypatch.setattr(reading, "read_bid", ok)
    assert run("bid", "run", "b1", *store) == 0
    assert "5 facts in the bid's list" in capsys.readouterr().out

    async def unavailable(bid, ledger, models, *, opts, decisions):
        raise ModelUnavailable("the model is not available")

    monkeypatch.setattr(reading, "read_bid", unavailable)
    assert run("bid", "run", "b1", *store) == 1
    assert "the model is not available" in capsys.readouterr().err


def test_eval_search_prints_the_report_and_writes_json(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "")  # no embedder: only the word ranking runs
    monkeypatch.setattr(cli, "load_env", lambda: None)
    facts = [{**fact("f_b1", "B", "Buyer is the County", [cite("p1.1", 1, "The County seeks bids.")]), "doc_no": 1},
             {**fact("f_r1", "R", "Vendor must keep 24/7 support", [cite("p3.1", 3, "Vendor shall give support.")]), "doc_no": 1}]
    make_bid(tmp_path, facts, name="b1")
    gold = tmp_path / "gold.yaml"
    gold.write_text("bid: b1\nquestions:\n  - id: q1\n    kind: lookup\n    question: Who is the buyer?\n    why: x\n"
                    "    needs:\n      - {doc: 1, text: Buyer is the County}\n")
    store, out = ["--store", str(tmp_path / "runs")], tmp_path / "ranks.json"
    assert run("eval", "search", gold, "--json", out, *store) == 0
    assert "1 questions, 1 needed facts, bid b1" in capsys.readouterr().out
    assert "q1" in json.dumps(json.loads(out.read_text()))


def test_eval_search_refuses_a_bad_gold_file_and_a_missing_one(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setattr(cli, "load_env", lambda: None)
    make_bid(tmp_path, MORE, name="b1")
    gold = tmp_path / "gold.yaml"
    gold.write_text("bid: b1\n")
    store = ["--store", str(tmp_path / "runs")]
    assert run("eval", "search", gold, *store) == 2
    assert "needs `bid` and a list of `questions`" in capsys.readouterr().err
    assert run("eval", "search", tmp_path / "none.yaml", *store) == 2
    assert "none.yaml" in capsys.readouterr().err
