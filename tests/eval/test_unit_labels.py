"""The unit label set: sampler, reference seeding, the file, the second annotator (scripted), the scorer, the review sheet."""

import json

import pytest
from bid.bidkit import pdf
from conftest import ScriptedClient

from fact_extractor import cli
from fact_extractor.eval import annotate, label_file, label_review, label_run, label_score
from fact_extractor.eval.score import Item
from fact_extractor.playbooks import load
from fact_extractor.read import read, tag

PB = load("rfp")
CODES = annotate.codes_of(PB)


def ids(n):
    return [f"p1.{i}" for i in range(1, n + 1)]


def test_the_sample_is_random_over_all_units_deterministic_and_in_document_order():
    a = label_file.sample_ids(ids(500), n=150, seed=1, doc_id="d")
    assert a == label_file.sample_ids(ids(500), n=150, seed=1, doc_id="d")
    assert a != label_file.sample_ids(ids(500), n=150, seed=2, doc_id="d")
    assert len(a) == len(set(a)) == 150 and a == sorted(a, key=ids(500).index)
    assert label_file.sample_ids(ids(10), n=150) == ids(10)  # a short document is labelled whole
    assert max(int(x[3:]) for x in a) > 400 and min(int(x[3:]) for x in a) < 100  # not the head of the document


def test_reference_cells_use_the_first_id_and_leave_contradictions_out():
    items = [Item("C", "t", ["p1.1", "p1.2"], ["R"]), Item("D", "t", ["p1.1"]), Item("Q", "t", ["p1.5", "p1.6"]),
             Item("B", "t", ["p1.9", "p1.2"])]
    cell, support = label_file.reference_cells(items)
    assert cell == {"p1.1": "D/C/R", "p1.9": "B"} and support == {"p1.2": "C/B"}


def test_the_file_round_trips_and_keeps_the_yardstick_free_of_the_extractor(tmp_path):
    units = [label_file.SampledUnit("p1.1", "1", "Due\tJune 10,\n2026."), label_file.SampledUnit("p1.2", "1", "Other.")]
    f = label_file.new_file(units, [Item("D", "x", ["p1.1"])], {"seed": "1"})
    label_file.write(tmp_path / "x.tsv", f)
    back = label_file.read(tmp_path / "x.tsv")
    assert back.meta == {"seed": "1"} and back.rows[0].text == "Due June 10, 2026." and back.rows[0].reference == "D"
    assert "extractor" not in (tmp_path / "x.tsv").read_text().splitlines()[1]
    (tmp_path / "bad.tsv").write_text("unit_id\tpage\n")
    with pytest.raises(label_file.LabelFileError):
        label_file.read(tmp_path / "bad.tsv")


def rows_of(*cells):
    return [label_file.Row(u, "1", u, ref, sec, unsure, human) for u, ref, sec, unsure, human in cells]


def test_the_annotator_sees_the_definitions_and_the_ids_but_not_the_extractor_and_a_miss_is_asked_again():
    doc = tag(read_md("# T\n\nProposals are due June 10.\n\nSend two copies.\n\nThanks.\n"))
    want = list(doc.anchors)
    calls = []

    def model(req):
        calls.append(req)
        asked = [i.strip() for i in req.task.splitlines()[2].split(",")]
        if len(calls) == 1:
            asked = asked[:-1]  # the first answer leaves the last unit out
        return "\n".join(f"{i}|{'D' if i == want[1] else '-'}|{'N' if i == want[2] else 'Y'}" for i in asked) + "\nEND|0\n"

    import asyncio
    got = asyncio.run(annotate.Annotator(doc, PB, ScriptedClient(model)).annotate(want))
    assert set(got) == set(want) and got[want[1]].label == "D" and not got[want[2]].sure and len(calls) == 2
    first = calls[0]
    assert "D = dates" in first.system and first.document == doc.text and first.effort == "high"
    assert "units of this document" not in first.task and "LABEL1" not in first.task
    assert annotate.parse("p9|R|Y\n" + want[0] + "|ZZ|Y\n", want, PB) == {}


def read_md(text):
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "a.md"
        p.write_text(text)
        return read(p, "a")


def run_rows(*labels):
    return [{"id": f"u{i}", "label": lab, "also": None} for i, lab in enumerate(labels)]


def test_continuations_take_the_code_of_the_unit_before_and_a_dangling_one_is_no_point():
    p = label_score.predictions(run_rows("=", "R", "=", "=", "-", "=", "D"), CODES)
    assert [x.codes for x in p.values()] == [(), ("R",), ("R",), ("R",), (), (), ("D",)]
    assert p["u2"].continued and not p["u1"].continued


def test_the_figures_over_reviewed_units_are_exact_and_unreviewed_units_are_left_out():
    rows = rows_of(("u0", "", "", "", "R"), ("u1", "", "", "", "R"), ("u2", "", "", "", "-"), ("u3", "", "", "", "-"),
                   ("u4", "", "", "", "C/R"), ("u5", "", "", "", "="), ("u6", "", "", "", ""))
    preds = label_score.predictions(run_rows("R", "D", "R", "-", "R", "=", "R"), CODES)
    s = label_score.score(rows, preds)
    f = s.reviewed
    assert (s.n_rows, s.n_reviewed) == (7, 6)
    assert dict(f.point) == {"tp": 4, "fp": 1, "tn": 1}  # u5: a yardstick continuation is a point, and the extractor made it one
    assert label_score.point_precision(f) == 0.8 and label_score.point_recall(f) == 1.0
    assert (f.right["R"], f.predicted["R"], f.wanted["R"]) == (2, 3, 3)  # u0 and u4 are right; u2 is a false R; u1 is a missed R
    assert f.confusion[("R", "D")] == 1 and f.confusion[("-", "R")] == 1 and f.confusion[("R", "R")] == 2
    text = label_score.report(s)
    assert "reviewed by a person 6, unreviewed 1" in text and "PROVISIONAL" in text


def test_provisional_figures_use_units_where_the_reference_and_the_second_agree():
    rows = rows_of(("u0", "R", "R", "", ""), ("u1", "", "-", "", ""), ("u2", "D", "R", "", ""), ("u3", "R", "R", "1", ""),
                   ("u4", "", "=", "", ""), ("u5", "C/R", "R", "", ""))
    assert [label_score.agreed(r) is not None for r in rows] == [True, True, False, False, False, True]
    s = label_score.score(rows, label_score.predictions(run_rows("R", "-", "R", "R", "R", "C"), CODES))
    assert s.n_reviewed == 0 and s.n_provisional == 3 and s.reviewed.units == 0
    assert label_score.point_precision(s.provisional) == 1.0 and "no units" in label_score.report(s)


def test_the_review_sheet_has_only_the_rows_a_person_must_decide_and_merges_back(tmp_path):
    f = label_file.LabelFile({"seed": "1"}, rows_of(("u0", "R", "R", "", ""), ("u1", "", "-", "", ""), ("u2", "D", "R", "", ""),
                                                    ("u3", "R", "R", "1", ""), ("u4", "R", "R", "", "R"), ("u5", "R", "", "", ""),
                                                    ("u6", "R", "R", "", "")))
    preds = label_score.predictions(run_rows("R", "-", "R", "R", "D", "R", "-"), CODES)
    chosen = label_review.sheet_rows(f, [preds])
    assert [(r.unit_id, why) for r, why in chosen] == [
        ("u2", ["reference and annotator differ"]), ("u3", ["annotator unsure"]), ("u5", ["no second label"]),
        ("u6", ["extractor differs (run 1)"])]
    sheet = label_review.write_sheet(chosen, f.meta, None)
    assert "extractor" not in sheet.splitlines()[1] and "extractor" in label_review.write_sheet(chosen, f.meta, preds).splitlines()[1]
    filled = sheet.replace("u2\t", "u2\t", 1).splitlines()
    cols = filled[1].split("\t")
    h = cols.index("human")
    out = [filled[0], filled[1]]
    for line in filled[2:]:
        c = line.split("\t")
        if c[0] == "u2":
            c[h] = "d/r"
        out.append("\t".join(c))
    merged, n = label_file.merge(f, label_review.read_sheet("\n".join(out) + "\n"), CODES)
    assert n == 1 and merged.rows[2].human == "D/R" and merged.rows[4].human == "R" and merged.rows[0].human == ""
    with pytest.raises(label_file.LabelFileError):
        label_file.merge(f, label_review.read_sheet("unit_id\thuman\nu0\tZ\n"), CODES)
    with pytest.raises(label_file.LabelFileError):
        label_file.merge(f, label_review.read_sheet("unit_id\thuman\nu99\tR\n"), CODES)


def test_the_commands_sample_annotate_score_review_and_merge(tmp_path, monkeypatch, capsys):
    doc = tmp_path / "RFP.pdf"
    doc.write_bytes(pdf("Proposals are due June 10, 2026.", "Send two copies.", "The vendor shall provide support.", "Thank you."))
    gold = tmp_path / "gold.txt"
    gold.write_text("D|Due|p1.1|\nS|Copies|p1.2|\n")
    tsv = tmp_path / "x.tsv"
    run = lambda *a: cli.main([str(x) for x in a])  # noqa: E731
    assert run("eval", "label-sample", doc, "--gold", gold, "--out", tsv, "--n", "3") == 0
    assert run("eval", "label-sample", doc, "--gold", gold, "--out", tsv) == 1  # a file that may hold a person's labels is not replaced
    file = label_file.read(tsv)
    assert len(file.rows) == 3 and "sha256" in file.meta
    answers = {r.unit_id: ("D" if r.reference == "D" else "S" if r.reference == "S" else "R" if "shall" in r.text else "-") for r in file.rows}

    def model(req):
        asked = [i.strip() for i in req.task.splitlines()[2].split(",")]
        return "\n".join(f"{i}|{answers[i]}|Y" for i in asked) + "\nEND|3\n"

    monkeypatch.setattr(cli.providers, "reader", lambda settings, model_=None: ScriptedClient(model))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(cli, "load_env", lambda: None)
    assert run("eval", "label-annotate", tsv, doc) == 0
    annotated = label_file.read(tsv)
    assert [r.second for r in annotated.rows] == [answers[r.unit_id] for r in annotated.rows] and annotated.meta["annotator"]
    assert annotated.meta["annotator_prompt"] == annotate.annotate_prompt(load(annotated.meta["playbook"]))  # the wording it was asked with
    result = tmp_path / "labels.json"
    result.write_text(json.dumps([{"id": r.unit_id, "label": "R", "also": None} for r in annotated.rows]))
    assert run("eval", "labels", tsv, "--result", result, "--json", tmp_path / "s.json") == 0
    out = capsys.readouterr().out
    assert "PROVISIONAL" in out and "reviewed by a person 0" in out
    assert json.loads((tmp_path / "s.json").read_text())["provisional_units"] == 2
    sheet = tmp_path / "sheet.tsv"
    assert run("eval", "label-review", tsv, "--result", result, "--out", sheet) == 0
    assert "units need a person" in capsys.readouterr().out
    lines = sheet.read_text().splitlines()
    head = lines[len([x for x in lines if x.startswith("#")])].split("\t")
    filled = [lines[0]] if lines[0].startswith("#") else []
    filled += [*[x for x in lines if x.startswith("#")][1:], "\t".join(head)]
    for line in lines[len([x for x in lines if x.startswith("#")]) + 1:]:
        c = line.split("\t")
        c[head.index("human")] = "-"
        filled.append("\t".join(c))
    sheet.write_text("\n".join(filled) + "\n")
    assert run("eval", "label-merge", tsv, sheet) == 0
    assert label_file.read(tsv).rows[0].human or label_file.read(tsv).rows[1].human or label_file.read(tsv).rows[2].human
    assert label_run.sha256_of(doc) == annotated.meta["sha256"]
