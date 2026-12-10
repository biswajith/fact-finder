"""The chat's summarise tool and the [[summary:ID]] line (DECISIONS 9.36). The completion model is scripted."""

import json

import pytest
from chatkit import ScriptedChat, call, ctx_of, run_chat, use
from ledger_kit import make_ledger

from fact_extractor.chat.blocks import clean_blocks
from fact_extractor.chat.errors import ToolError
from fact_extractor.chat import ChatStore
from fact_extractor.domain.usage import Usage
from fact_extractor.llm import CallLog, Scripted
from fact_extractor.settings import Settings
from fact_extractor.chat.holder import ModelHolder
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
    svc = ModelHolder(Scripted(completions=_answers(fact)))
    got = await use(ctx_of(ledger, svc), "summarise", about="the bid")
    wid = got["summary_id"]
    assert got["marker"] == f"[[summary:{wid}]]" and got["sections"] == [{"heading": "Scope", "text": fact["text"], "checked": True}]
    assert stored_writeups(ledger.bid.paths) == {wid}
    assert stored_writeup(ledger.bid.paths, wid)["sections"][0]["fact_ids"] == [fact["fact_id"]]
    assert clean_blocks(f"Here it is. {got['marker']}", set(), writeups={wid}) == f"Here it is.\n{got['marker']}"


async def test_summarise_says_when_it_was_cut_to_the_first_facts(tmp_path, monkeypatch):
    from fact_extractor.chat import tools_writeup
    from fact_extractor.summaries import writeup

    ledger = make_ledger(tmp_path)
    fact = ledger.state().visible()[0]
    monkeypatch.setattr(writeup, "MAX_FACTS", 1)
    monkeypatch.setattr(tools_writeup, "MAX_FACTS", 1)
    got = await use(ctx_of(ledger, ModelHolder(Scripted(completions=_answers(fact)))), "summarise", about="the bid")
    assert "Only the first 1 facts were summarised" in got["note"] and "fact_ids" in got["note"] and "doc_no" in got["note"]


async def test_summarise_with_no_facts_to_summarise_is_an_error(tmp_path):
    ledger = make_ledger(tmp_path)
    with pytest.raises(ToolError, match="leave doc_no out"):
        await use(ctx_of(ledger, ModelHolder(Scripted())), "summarise", about="document 99", doc_no=99)


class _Logging:
    """A completion model that keeps a call log, as the real one does."""

    def __init__(self, answers) -> None:
        self.inner, self.log = Scripted(completions=answers), CallLog()

    async def ask(self, system: str, user: str, purpose: str = "", *, effort: str | None = None,
                  max_tokens: int | None = None) -> str:
        out = await self.inner.ask(system, user, purpose, effort=effort)
        self.log.record(purpose, "gpt-6-luna", Usage(2000, 500, 300), seconds=0.1)
        return out


async def test_the_writeups_own_model_calls_are_in_the_turns_log_and_totals(tmp_path):
    ledger = make_ledger(tmp_path)
    fact = ledger.state().visible()[0]
    svc = ModelHolder(_Logging(_answers(fact)))
    model = ScriptedChat([call("summarise", about="the bid")], ["Here it is."])
    await run_chat(ledger, svc, model, "Summarise the bid.")
    store = ChatStore(ledger.bid)
    log = store.events(store.session())
    calls = [e for e in log if e["event"] == "llm_call"]
    assert [c["purpose"] for c in calls] == ["loop", "writeup_plan", "writeup_write", "loop"]
    plan = calls[1]
    assert (plan["input_tokens"], plan["cached_tokens"], plan["output_tokens"], plan["model"]) == (2000, 500, 300, "gpt-6-luna")
    assert plan["cost_usd"] > 0 and plan["tools_offered"] == 0 and plan["seconds"] >= 0
    totals = log[-1]["totals"]
    assert totals["llm_calls"] == 4 and totals["input_tokens"] == 4000 and totals["cost_usd"] >= 2 * plan["cost_usd"]


async def test_a_writeup_call_is_logged_without_tokens_when_its_model_keeps_no_log(tmp_path):
    ledger = make_ledger(tmp_path)
    fact = ledger.state().visible()[0]
    model = ScriptedChat([call("summarise", about="the bid")], ["Here it is."])
    await run_chat(ledger, ModelHolder(Scripted(completions=_answers(fact))), model, "Summarise the bid.")
    store = ChatStore(ledger.bid)
    calls = [e for e in store.events(store.session()) if e["event"] == "llm_call" and e["purpose"].startswith("writeup")]
    assert len(calls) == 2 and all("input_tokens" not in c and "cost_usd" not in c for c in calls)


def test_a_summary_line_is_kept_only_for_a_writeup_the_bid_stored():
    text = "Summary:\n[[summary:w_0123456789]]\n[[summary:w_9999999999]]\n[[summary:w_0123456789,w_9999999999]]"
    assert clean_blocks(text, set(), writeups={"w_0123456789"}) == "Summary:\n[[summary:w_0123456789]]\n"  # a dropped last line leaves its break


async def test_a_writeup_reaches_the_reply_through_compose_when_the_draft_is_cut(tmp_path):
    ledger = make_ledger(tmp_path)
    svc = ModelHolder(Scripted(completions=_answers(ledger.state().visible()[0])))
    model = ScriptedChat([call("summarise", "c1", about="the bid")], ["Zq9 the write-up ", "is here."], ["Here it is."])
    events = await run_chat(ledger, svc, model, "Summarise the bid", settings=Settings(compose_effort="low"))
    [wid] = stored_writeups(ledger.bid.paths)
    assert [c.effort for c in model.chat_calls] == [None, None, "low"]
    asked = str(model.seen[2])  # compose is sent the tool result with its marker, and none of the cut text
    assert f"[[summary:{wid}]]" in asked and "Zq9" not in asked
    assert events[-1]["message"]["text"] == "Here it is."
