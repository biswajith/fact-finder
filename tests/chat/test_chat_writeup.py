"""The chat's summarise tool and the [[summary:ID]] line (DECISIONS 1.18). The completion model is scripted."""

import json

import pytest
from chatkit import ScriptedChat, call, ctx_of, make_ledger, run_chat, use

from fact_extractor.chat.blocks import clean_blocks
from fact_extractor.chat.errors import ToolError
from fact_extractor.llm import Scripted
from fact_extractor.settings import Settings
from fact_extractor.summaries import SummaryService
from fact_extractor.summaries.writeup import stored_writeup, stored_writeups


def _answers(fact: dict):
    """The plan cites the fact in its own words; the writer writes them."""
    def answer(system: str, user: str) -> str:
        if system.startswith("You plan"):
            assert f"[{fact['fact_id']}]" in user and "The customer asked for: the bid" in user
            return json.dumps({"title": "The bid", "sections": [
                {"heading": "Scope", "show": [], "takeaway": "", "claims": [{"statement": fact["text"], "fact_ids": [fact["fact_id"]]}]}]})
        assert json.loads(user)["sections"][0]["claims"] == [fact["text"]]
        return json.dumps({"title": "The bid", "sections": [{"heading": "Scope", "text": fact["text"]}]})
    return answer


async def test_summarise_writes_checks_and_stores_a_writeup_and_gives_its_marker(tmp_path):
    ledger = make_ledger(tmp_path)
    fact = ledger.state().visible()[0]
    svc = SummaryService(Scripted(completions=_answers(fact)))
    got = await use(ctx_of(ledger, svc), "summarise", about="the bid")
    wid = got["summary_id"]
    assert got["marker"] == f"[[summary:{wid}]]" and got["sections"] == [{"heading": "Scope", "text": fact["text"], "checked": True}]
    assert stored_writeups(ledger.bid.paths) == {wid}
    assert stored_writeup(ledger.bid.paths, wid)["sections"][0]["fact_ids"] == [fact["fact_id"]]
    assert clean_blocks(f"Here it is. {got['marker']}", set(), writeups={wid}) == f"Here it is.\n{got['marker']}"


async def test_summarise_with_no_facts_to_summarise_is_an_error(tmp_path):
    ledger = make_ledger(tmp_path)
    with pytest.raises(ToolError, match="no facts"):
        await use(ctx_of(ledger, SummaryService(Scripted())), "summarise", about="document 99", doc_no=99)


def test_a_summary_line_is_kept_only_for_a_writeup_the_bid_stored():
    text = "Summary:\n[[summary:w_0123456789]]\n[[summary:w_9999999999]]\n[[summary:w_0123456789,w_9999999999]]"
    assert clean_blocks(text, set(), writeups={"w_0123456789"}) == "Summary:\n[[summary:w_0123456789]]\n"  # a dropped last line leaves its break


async def test_a_writeup_reaches_the_reply_through_compose_when_the_draft_is_cut(tmp_path):
    ledger = make_ledger(tmp_path)
    svc = SummaryService(Scripted(completions=_answers(ledger.state().visible()[0])))
    model = ScriptedChat([call("summarise", "c1", about="the bid")], ["Zq9 the write-up ", "is here."], ["Here it is."])
    events = await run_chat(ledger, svc, model, "Summarise the bid", settings=Settings(compose_effort="low"))
    [wid] = stored_writeups(ledger.bid.paths)
    assert [c.effort for c in model.chat_calls] == [None, None, "low"]
    asked = str(model.seen[2])  # compose is sent the tool result with its marker, and none of the cut text
    assert f"[[summary:{wid}]]" in asked and "Zq9" not in asked
    assert events[-1]["message"]["text"] == "Here it is."
