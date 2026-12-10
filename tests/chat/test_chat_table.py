"""The chat's table tool and the [[table:ID]] line (docs/archive/widget-table-plan.md). The completion model is scripted."""

import json

import pytest
from chatkit import ScriptedChat, call, ctx_of, run_chat, use
from ledger_kit import make_ledger
from ledger_kit import cite, fact

from fact_extractor.chat import ChatStore
from fact_extractor.chat.blocks import clean_blocks
from fact_extractor.chat.errors import ToolError
from fact_extractor.chat.timing import of_events
from fact_extractor.llm import Scripted
from fact_extractor.chat.holder import ModelHolder
from fact_extractor.summaries.table import TABLE_SYSTEM, stored_table, stored_tables

FACTS = [
    fact("f_u1", "S", "The service has 1,200 users in 2025", [cite("p1.1", 1, "1,200 users in 2025.")]),
    fact("f_u2", "S", "Users grow to 2.5k in 2026", [cite("p1.2", 1, "Around 2.5k users in 2026.")]),
    fact("f_p2", "D", "Go-live is 1 June 2026", [cite("p2.2", 2, "Go-live: 1 June 2026.")]),
]
ROWS = [{"cells": ["2025", "1,200 users"], "fact_ids": ["f_u1"]},
        {"cells": ["2026", "3,000 users"], "fact_ids": ["f_u2"]}]  # 3,000 is in no fact
IDS = ["f_u1", "f_u2", "f_p2"]


def _svc(rows=ROWS) -> ModelHolder:
    def answer(system: str, user: str) -> str:
        assert system == TABLE_SYSTEM and "COLUMNS\n" in user
        return json.dumps({"title": "Users by year", "rows": rows})
    return ModelHolder(Scripted(completions=answer))


async def test_table_stores_a_checked_table_and_gives_its_marker_counts_and_uncovered_facts(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    got = await use(ctx_of(ledger, _svc()), "table", about="users by year", columns=["Year", "Users"], fact_ids=IDS)
    tid = got["table_id"]
    assert got["marker"] == f"[[table:{tid}]]" and got["title"] == "Users by year" and got["columns"] == ["Year", "Users"]
    assert got["rows"] == 1 and got["dropped"] == 1 and "cells" not in json.dumps(got)  # the cells stay with the stored table
    assert got["uncovered"] == [{"fact_id": "f_u2", "text": FACTS[1]["text"]}, {"fact_id": "f_p2", "text": FACTS[2]["text"]}]
    assert stored_tables(ledger.bid.paths) == {tid}
    stored = stored_table(ledger.bid.paths, tid)
    assert stored["rows"] == [{"cells": ["2025", "1,200 users"], "fact_ids": ["f_u1"], "changes": []}] and stored["about"] == "users by year"


async def test_table_lists_at_most_twenty_uncovered_facts_and_counts_the_rest(tmp_path, monkeypatch):
    from fact_extractor.chat import tools_table

    monkeypatch.setattr(tools_table, "LISTED", 1)
    got = await use(ctx_of(make_ledger(tmp_path, FACTS), _svc()), "table", about="users", columns=["Year", "Users"], fact_ids=IDS)
    assert len(got["uncovered"]) == 1 and got["uncovered_more"] == 1


async def test_table_says_when_it_was_cut_to_the_first_facts(tmp_path, monkeypatch):
    from fact_extractor.chat import tools_table

    monkeypatch.setattr(tools_table, "MAX_FACTS", 2)
    monkeypatch.setattr("fact_extractor.summaries.writeup.MAX_FACTS", 2)
    got = await use(ctx_of(make_ledger(tmp_path, FACTS), _svc()), "table", about="users", columns=["Year", "Users"], fact_ids=IDS)
    assert "Only the first 2 facts were tabulated" in got["note"] and "fact_ids" in got["note"] and "doc_no" in got["note"]


@pytest.mark.parametrize("columns, message", [
    (["Year"], "give 2 to 5 column names, not 1"),
    (["A", "B", "C", "D", "E", "F"], "give 2 to 5 column names, not 6"),
    (["Year", "  "], "a column name is empty"),
    (["Year", "x" * 41], "is 41 characters; a column name is at most 40"),
    (["Year", "Users", "Year"], "Year is given more than once"),
    (["Year", "Users", " Source "], "leave out Source; every row already shows the facts it cites"),
])
async def test_each_column_problem_is_refused_by_name_with_its_limit_and_nothing_is_written(tmp_path, columns, message):
    ledger = make_ledger(tmp_path, FACTS)
    svc = _svc()
    with pytest.raises(ToolError, match=message):
        await use(ctx_of(ledger, svc), "table", about="users", columns=columns, fact_ids=IDS)
    assert stored_tables(ledger.bid.paths) == set() and svc.model.asked == []


async def test_a_table_of_the_whole_bid_is_refused(tmp_path):
    with pytest.raises(ToolError, match="give fact_ids .* or doc_no"):
        await use(ctx_of(make_ledger(tmp_path, FACTS), _svc()), "table", about="users", columns=["Year", "Users"])


async def test_fact_ids_and_doc_no_together_are_refused(tmp_path):
    with pytest.raises(ToolError, match="doc_no or fact_ids, not both"):
        await use(ctx_of(make_ledger(tmp_path, FACTS), _svc()), "table", about="users", columns=["Year", "Users"], fact_ids=IDS, doc_no=1)


async def test_an_unknown_fact_or_document_is_refused(tmp_path):
    ctx = ctx_of(make_ledger(tmp_path, FACTS), _svc())
    with pytest.raises(ToolError, match="no fact f_nope"):
        await use(ctx, "table", about="users", columns=["Year", "Users"], fact_ids=["f_u1", "f_nope"])
    with pytest.raises(ToolError, match="leave doc_no out"):
        await use(ctx, "table", about="users", columns=["Year", "Users"], doc_no=99)


async def test_a_table_no_row_of_which_holds_up_is_an_error_that_says_so(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    with pytest.raises(ToolError, match="the table could not be written: no row"):
        await use(ctx_of(ledger, _svc(ROWS[1:])), "table", about="users", columns=["Year", "Users"], fact_ids=IDS)
    assert stored_tables(ledger.bid.paths) == set()


class _Logging:
    """A completion model that keeps a call log, as the real one does."""

    def __init__(self) -> None:
        from fact_extractor.llm import CallLog

        self.inner, self.log = Scripted(completions=lambda s, u: json.dumps({"title": "T", "rows": ROWS[:1]})), CallLog()

    async def ask(self, system: str, user: str, purpose: str = "", *, effort: str | None = None,
                  max_tokens: int | None = None) -> str:
        from fact_extractor.domain.usage import Usage

        out = await self.inner.ask(system, user, purpose, effort=effort)
        self.log.record(purpose, "gpt-6-luna", Usage(2000, 500, 300), seconds=0.1)
        return out


async def test_the_tables_model_call_is_in_the_turns_log_and_its_own_timing_group(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    model = ScriptedChat([call("table", about="users", columns=["Year", "Users"], fact_ids=IDS)], ["Here it is."])
    events = await run_chat(ledger, ModelHolder(_Logging()), model, "Put the users in a table.")
    store = ChatStore(ledger.bid)
    log = store.events(store.session())
    calls = [e for e in log if e["event"] == "llm_call"]
    assert [c["purpose"] for c in calls] == ["loop", "widget_table", "loop"]
    assert (calls[1]["input_tokens"], calls[1]["output_tokens"]) == (2000, 300) and calls[1]["cost_usd"] > 0
    assert of_events(log).spend["table write"].calls == 1
    assert [(e["name"], e["label"], e["ok"]) for e in events if e["type"] == "tool"] == [("table", "Made a table", True)]


def test_a_table_line_is_kept_only_for_a_table_the_bid_stored_and_gets_a_line_of_its_own():
    text = "Table:\n[[table:t_0123456789]]\n[[table:t_9999999999]]\n[[table:t_0123456789,t_9999999999]]"
    assert clean_blocks(text, set(), tables={"t_0123456789"}) == "Table:\n[[table:t_0123456789]]\n"
    assert clean_blocks("Here: [[table:t_0123456789]] done", set(), tables={"t_0123456789"}) == "Here:\n[[table:t_0123456789]]\ndone"
    assert clean_blocks("[[table:t_0123456789]]", set(), writeups={"t_0123456789"}, charts={"t_0123456789"}) == ""  # a table, not a chart or write-up
