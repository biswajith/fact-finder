"""Tables written for widgets (docs/archive/widget-table-plan.md): DEFINE and REFINE choose the shape and columns; a row is kept
only when every figure in it is in the facts it cites; the facts no row cites are listed; long tables are written in
batches and joined in the facts' order. The model is scripted."""

import json

import pytest
from ledger_kit import MORE
from widgetkit import DEFINED, REFINED, widget_model

from fact_extractor.ledger import BadRequest
from fact_extractor.llm import Scripted
from fact_extractor.store.layout import BidPaths
from fact_extractor.summaries import table as T
from fact_extractor.summaries import widgets as W
from fact_extractor.summaries.define import define, refine
from fact_extractor.summaries.writeup import Ask

FACTS = [{"fact_id": "f_1", "category": "R", "text": "Keep liability cover of $1,000,000"},
         {"fact_id": "f_2", "category": "R", "text": "Report each month"},
         {"fact_id": "f_3", "category": "R", "text": "Keep a local office"}]


def test_a_table_needs_two_to_five_short_columns_and_a_model_answer_falls_back():
    assert W.checked_form({"shape": "table", "columns": [" Item ", "Item", "When", *"abcdef"]})["columns"] == ["Item", "When", "a", "b", "c"]
    with pytest.raises(BadRequest):
        W.checked_form({"shape": "table", "columns": ["Item"]})
    with pytest.raises(BadRequest):
        W.checked_form({"shape": "chart"})  # a chart is only pinned from the chat
    assert W.checked_form({"shape": "writeup", "columns": ["x", "y"]}) == {"shape": "writeup", "columns": []}
    table = {"shape": "table", "columns": ["Item", "When"]}
    assert W.form_of({"shape": "table", "columns": ["Only"]}, {"shape": "writeup"}) == {"shape": "writeup", "columns": []}
    assert W.form_of({"shape": "table"}, table) == table  # columns kept from before
    assert W.form_of({}, table) == table and W.form_of({"shape": "nope"}, {"shape": "writeup"})["shape"] == "writeup"


async def test_define_proposes_a_table_with_its_columns_and_refine_changes_them():
    asked = await define(widget_model(defined={**DEFINED, "shape": "table", "columns": ["Deadline", "Date"]}), "a table of every deadline", MORE)
    assert asked["shape"] == "table" and asked["columns"] == ["Deadline", "Date"]
    model = widget_model(refined={**REFINED, "columns": ["Deadline", "Date", "Who"]})
    got = await refine(model, about="Deadlines", scope={"codes": ["D"]}, said="add who", facts=MORE, form=asked)
    assert got["shape"] == "table" and got["columns"] == ["Deadline", "Date", "Who"]
    assert '"shape": "table", "columns": ["Deadline", "Date"]' in model.asked[0][1]  # it is told how it is drawn now
    kept = await refine(widget_model(), about="Deadlines", scope={"codes": ["D"]}, said="not the questions one", facts=MORE, form=asked)
    assert kept["shape"] == "table" and kept["columns"] == ["Deadline", "Date"]  # an answer without them keeps them


def test_an_answer_gives_each_row_exactly_its_columns():
    title, rows = T.parse_rows(json.dumps({"title": "Cover", "rows": [
        {"cells": ["a", "b", "c"], "fact_ids": ["f_1", "f_1"]}, {"cells": ["a"], "fact_ids": ["f_2"]}, {"cells": "x"}]}), 2)
    assert title == "Cover"
    assert rows == [{"cells": ["a", "b"], "fact_ids": ["f_1"]}, {"cells": ["a", ""], "fact_ids": ["f_2"]}, {"cells": ["", ""], "fact_ids": []}]


def test_a_row_is_kept_only_when_its_figures_are_in_its_facts_and_rows_follow_the_facts():
    rows = [{"cells": ["Office", "local"], "fact_ids": ["f_3"]},
            {"cells": ["Liability", "$1,000,000"], "fact_ids": ["f_1"]},
            {"cells": ["Liability", "$2,000,000"], "fact_ids": ["f_1"]},  # not in its fact
            {"cells": ["Report", "monthly"], "fact_ids": ["f_9"]},  # cites no fact it was given
            {"cells": ["", ""], "fact_ids": ["f_2"]}]  # says nothing
    kept, dropped = T.check_rows(rows, FACTS)
    assert [r["cells"][1] for r in kept] == ["$1,000,000", "local"] and dropped == 3
    assert T.uncovered(kept, FACTS) == [{"fact_id": "f_2", "text": "Report each month"}]


async def test_a_table_is_written_in_batches_checked_and_stored(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "BATCH", 2)
    model = widget_model()
    paths = BidPaths(tmp_path)
    out = await T.write_table(model, paths, Ask("Every obligation", FACTS, lambda _: []), columns=["Obligation", "Detail"])
    assert len(model.asked) == 2  # 3 facts in batches of 2
    assert [r["fact_ids"] for r in out["rows"]] == [["f_1"], ["f_2"], ["f_3"]] and out["uncovered"] == []
    assert out["checks"] == {"facts": 3, "rows": 3, "dropped": 0, "uncovered": 0} and out["columns"] == ["Obligation", "Detail"]
    assert T.stored_table(paths, out["id"])["rows"] == out["rows"] and T.stored_table(paths, "t_nope") is None


async def test_a_table_with_no_row_that_holds_up_is_refused(tmp_path):
    bad = Scripted(completions=[json.dumps({"rows": [{"cells": ["Liability", "$5"], "fact_ids": ["f_1"]}]})])
    with pytest.raises(ValueError, match="no row"):
        await T.write_table(bad, BidPaths(tmp_path), Ask("Cover", FACTS[:1], lambda _: []), columns=["Item", "Limit"])


def test_a_row_may_cite_a_change_and_one_giving_the_replaced_value_is_dropped():
    from fact_extractor.summaries.fingerprint import Change

    change = Change("C1", "value", "cover.limit", "Cover limit", "$2,000,000", "$1,000,000", ("f_1",), "2026-12-05T10:00:00Z", "")
    facts = [{**FACTS[0], "key": "cover.limit", "value": "$1,000,000", "value_now": {"key": "cover.limit", "value": "$2,000,000", "status": "decided"}}]
    _, rows = T.parse_rows(json.dumps({"rows": [{"cells": ["Liability", "$2,000,000"], "fact_ids": ["f_1", "C1"]},
                                                {"cells": ["Liability", "$1,000,000"], "fact_ids": ["f_1"]}]}), 2)
    assert rows[0]["fact_ids"] == ["f_1"] and rows[0]["change_ids"] == ["C1"] and "change_ids" not in rows[1]
    kept, dropped = T.check_rows(rows, facts, [change])
    assert kept == [{"cells": ["Liability", "$2,000,000"], "fact_ids": ["f_1"],
                     "changes": [{"kind": "value", "ref": "cover.limit", "label": "Cover limit: $1,000,000 → $2,000,000"}]}] and dropped == 1


def test_a_table_as_csv_quotes_every_cell_adds_sources_and_guards_formulas():
    table = {"title": "Limits, 2027", "columns": ["Item", "Change"],
             "rows": [{"cells": ["=SUM(A1)", "-5%"], "fact_ids": ["f_1", "f_2"]},
                      {"cells": ['say "hi"', "-12.5"], "fact_ids": ["f_3"]},
                      {"cells": ["+1 call", "@home"], "fact_ids": []},
                      {"cells": ["-all", "café"], "fact_ids": ["f_4"]}]}
    assert T.table_csv(table) == (
        '\ufeff"Item","Change","Sources"\r\n'
        '"\'=SUM(A1)","-5%","f_1; f_2"\r\n'
        '"say ""hi""","-12.5","f_3"\r\n'
        '"\'+1 call","\'@home",""\r\n'
        '"\'-all","café","f_4"\r\n')
    assert T.csv_name(table) == "limits-2027.csv" and T.csv_name({"title": "Écart"}) == "ecart.csv" and T.csv_name({"title": "!!"}) == "table.csv"
