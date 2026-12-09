"""Outputs in the Bids-page answer: the MADE part of a bid's block, and which output markers reach the answer. The model is scripted."""

import json

from chatkit import ScriptedChat, call
from homekit import Home, two_bids

from fact_extractor.chat.home import home_chat
from fact_extractor.chat.home.blocks import clean_home
from fact_extractor.chat.home.combine import blocks_text
from fact_extractor.chat.home.lookups import Found
from fact_extractor.chat.home.outputs import Made, made_in, made_text, stored_outputs
from fact_extractor.llm import Scripted
from fact_extractor.summaries import SummaryService
from fact_extractor.summaries.table import stored_tables

FACTS = {"alpha": {"f_a2"}, "beta": {"f_b2"}}
BIDS = ["alpha", "beta"]
STORED = {"alpha": {"table": {"t_aaaaaaaaaa"}, "chart": {"c_aaaaaaaaaa"}, "calendar": {"k_aaaaaaaaaa"}, "summary": {"w_aaaaaaaaaa"}},
          "beta": {"table": {"t_bbbbbbbbbb"}}}


def test_made_is_one_line_for_each_output_with_the_marker_and_the_title():
    made = [Made("table", "t_aaaaaaaaaa", "Key dates"), Made("chart", "c_aaaaaaaaaa", "Cost\nby year")]
    assert made_text("alpha", made) == "MADE\n[[table:alpha/t_aaaaaaaaaa]] Key dates\n[[chart:alpha/c_aaaaaaaaaa]] Cost by year"
    assert made_text("alpha", []) == ""


def test_the_made_part_ends_the_block_and_is_never_cut():
    found = Found("alpha", "Alpha", [("search", '{"hits": ["' + "x" * 50_000 + '"]}')], "f" * 500, "{}", [Made("table", "t_aaaaaaaaaa", "Key dates")])
    block = blocks_text([found])
    assert block.endswith("MADE\n[[table:alpha/t_aaaaaaaaaa]] Key dates") and block.index("FINDINGS") < block.index("search result")
    assert "MADE" not in blocks_text([Found("alpha", "Alpha", [], "x")])


def test_a_failed_call_or_an_output_the_bid_does_not_have_is_not_made(tmp_path):
    h = two_bids(tmp_path, ScriptedChat())
    paths = h.ledger_of("alpha").bid.paths
    results = [("table", json.dumps({"error": "columns: give 2 to 8 column names"})), ("table", json.dumps({"table_id": "t_0000000000"})),
               ("search", json.dumps({"table_id": "t_0000000000"})), ("chart", "not json")]
    assert made_in(paths, results) == []


def test_a_marker_stays_only_with_its_bid_in_the_conversation_and_the_output_stored():
    text = "\n".join(["[[table:alpha/t_aaaaaaaaaa]]", "[[table:beta/t_aaaaaaaaaa]]", "[[table:t_aaaaaaaaaa]]", "[[chart:alpha/t_aaaaaaaaaa]]",
                      "[[chart:alpha/c_aaaaaaaaaa]]", "[[calendar:alpha/k_aaaaaaaaaa]]", "[[summary:alpha/w_aaaaaaaaaa]]",
                      "[[table:beta/t_bbbbbbbbbb]]", "[[table:gamma/t_aaaaaaaaaa]]"])
    assert clean_home(text, FACTS, BIDS, outputs=STORED).split("\n") == [
        "[[table:alpha/t_aaaaaaaaaa]]", "[[chart:alpha/c_aaaaaaaaaa]]", "[[calendar:alpha/k_aaaaaaaaaa]]", "[[summary:alpha/w_aaaaaaaaaa]]",
        "[[table:beta/t_bbbbbbbbbb]]"]
    assert clean_home(text, FACTS, ["beta"], outputs=STORED) == "[[table:beta/t_bbbbbbbbbb]]"
    assert clean_home("[[table:alpha/t_aaaaaaaaaa]]", FACTS, BIDS) == ""  # nothing stored is known


def test_an_output_marker_in_a_sentence_gets_a_line_of_its_own():
    got = clean_home("Here it is [[table:alpha/t_aaaaaaaaaa]] for Alpha.", FACTS, BIDS, outputs=STORED)
    assert got == "Here it is\n[[table:alpha/t_aaaaaaaaaa]]\nfor Alpha."


class Copying(ScriptedChat):
    """Writes the combined answer (its fourth call) with the first marker its MADE part lists, and two that nothing stored."""

    async def stream(self, messages, tools, **kw):  # type: ignore[no-untyped-def,override]
        if len(self.chat_calls) == 3:
            block = next(m["content"] for m in messages if "NARRATIVE PROPOSAL alpha" in str(m.get("content")))
            marker = block.split("MADE\n")[1].split(" ")[0]
            self.turns = [[f"Here it is.\n{marker}\n[[table:alpha/t_0000000000]]\n[[table:beta/t_bbbbbbbbbb]]\n[[chart:alpha/c_0000000000]]"]]
        async for item in super().stream(messages, tools, **kw):
            yield item


async def test_a_lookup_that_makes_a_table_lists_it_as_made_and_its_marker_reaches_the_answer(tmp_path):
    def table_answer(_system: str, _user: str) -> str:
        return json.dumps({"title": "Key dates", "rows": [{"cells": ["Proposals due", "March 3 2027"], "fact_ids": ["f_a2"]}]})

    model = Copying([call("table", about="key dates", columns=["Event", "Date"], fact_ids=["f_a2"])], ["Looked."],
                    ['{"steps": ["Answer"], "findings": "Alpha is due March 3 (f_a2)"}'])
    h: Home = two_bids(tmp_path, model)
    h.agent.summaries_of = lambda _id: SummaryService(Scripted(completions=table_answer))
    events = [e async for e in home_chat(h.agent, "Make a table of Alpha's key dates", ["alpha"])]
    tools = [t for t in events if t["type"] == "tool"]
    assert [(t["name"], t["ok"]) for t in tools] == [("table", True)]
    tid = next(iter(stored_tables(h.ledger_of("alpha").bid.paths)))
    assert stored_outputs(h.ledger_of("alpha").bid.paths)["table"] == {tid}
    block = next(m["content"] for m in model.seen[3] if "NARRATIVE PROPOSAL alpha" in str(m["content"]))
    assert block.endswith(f"MADE\n[[table:alpha/{tid}]] Key dates")
    assert events[-1]["message"]["text"] == f"Here it is.\n[[table:alpha/{tid}]]"  # the others are not stored, or not in the context
    assert h.ledger_of("alpha").log() == []  # an output is not a change to the bid's facts
