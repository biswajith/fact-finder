"""The cited facts of a card's answer and its unchecked prose figures (chat/card_cites.py). No model is called."""

import json

from chatkit import use
from ledger_kit import make_ledger
from chatkit import ctx_of
from ledger_kit import cite, fact

from fact_extractor.chat.card_cites import card_cites
from fact_extractor.llm import Scripted
from fact_extractor.chat.holder import ModelHolder

FACTS = [
    fact("f_u1", "S", "The service has 1,200 users in 2025", [cite("p1.1", 1, "1,200 users in 2025.")]),
    fact("f_u2", "S", "Users grow to 2.5k in 2026", [cite("p1.2", 1, "Around 2.5k users in 2026.")]),
    fact("f_d1", "D", "Go-live is 1 June 2026", [cite("p2.2", 2, "Go-live: 1 June 2026.")]),
    fact("f_x1", "S", "Support is 24/7", [cite("p3.1", 3, "Support is 24/7.")]),
]
BY_ID = {f["fact_id"]: f for f in FACTS}


async def _blocks(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    rows = [{"cells": ["2025", "1,200 users"], "fact_ids": ["f_u1"]}, {"cells": ["2026", "2.5k users"], "fact_ids": ["f_u2"]}]
    ctx = ctx_of(ledger, ModelHolder(Scripted(completions=lambda s, u: json.dumps({"title": "Users", "rows": rows}))))
    table = await use(ctx, "table", about="users", columns=["Year", "Users"], fact_ids=["f_u1", "f_u2"])
    chart = await use(ctx, "chart", kind="bar", title="Users", unit="users",
                      points=[{"label": "2025", "value": 1200, "fact_ids": ["f_u1"]}])
    cal = await use(ctx, "calendar", title="Dates", events=[{"name": "Go-live 1 June 2026", "fact_id": "f_d1"}])
    return ledger, table["marker"], chart["marker"], cal["marker"]


async def test_the_cited_facts_include_those_in_the_blocks_the_answer_shows(tmp_path):
    ledger, table, chart, cal = await _blocks(tmp_path)
    answer = f"Go-live is 1 June 2026 [f_d1].\n{table}\n{chart}\n{cal}\n[[source:f_x1]]\n[[timeline:f_u1,f_d1]]"
    got = card_cites(answer, BY_ID, ledger.bid.paths)
    assert got.cited == ("f_d1", "f_u1", "f_u2", "f_x1") and got.unknown == () and got.unchecked == ()


def test_an_id_the_bid_does_not_have_is_listed_apart_and_not_cited(tmp_path):
    got = card_cites("Due on the day [f_u1, f_gone].\n[[source:f_nope]]\n[[table:t_0000000000]]", BY_ID, make_ledger(tmp_path, FACTS).bid.paths)
    assert got.cited == ("f_u1",) and got.unknown == ("f_gone", "f_nope")


def test_a_prose_figure_no_cited_fact_states_is_listed(tmp_path):
    paths = make_ledger(tmp_path, FACTS).bid.paths
    answer = "\n".join([
        "# Users",
        "- 1,200 users in 2025 [f_u1]",       # backed by the fact it cites
        "1. About 3,000 users in 2026 [f_u1]",  # not: the fact it cites says 1,200 (the list marker is not a figure)
        "Go-live is on 1 June 2026 [f_d1].",
        "Go-live moves to 9 July 2026.",       # names no fact: looked for in every cited fact, and not there
        "Support is 24/7 [f_x1]; nothing else is stated.",
        "| Year | Users | Source |", "|---|---|---|", "| 2025 | 1,200 | [f_u1] |",
    ])
    got = card_cites(answer, BY_ID, paths)
    assert got.unchecked == ("1. About 3,000 users in 2026 [f_u1]", "Go-live moves to 9 July 2026.")


def test_a_line_without_a_figure_and_the_ids_digits_are_never_unchecked(tmp_path):
    answer = "The documents do not state the evaluation method.\nThe buyer is named in [f_u1].\n[[more:Show more]]"
    got = card_cites(answer, BY_ID, make_ledger(tmp_path, FACTS).bid.paths)
    assert got.unchecked == () and got.cited == ("f_u1",)


def test_a_long_unchecked_line_is_clipped(tmp_path):
    got = card_cites("Costs 9,999 " + "x " * 200, BY_ID, make_ledger(tmp_path, FACTS).bid.paths)
    assert len(got.unchecked[0]) == 200 and got.unchecked[0].endswith("…")
