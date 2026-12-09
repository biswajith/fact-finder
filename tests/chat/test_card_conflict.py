"""Overview cards after a conflict's answer (chat/card_runner.py `queue_after_conflict`, F10 WP6): the cards whose answer went stale are
queued at once with the reason `conflict_answered` and the conflict named, after an answer, after a run that wrote, and after a take back,
and the debounced pass never queues them a second time. The model is scripted."""

import asyncio
import sys
from pathlib import Path

from cardkit import CardChat, agent_of, runner_over
from chatkit import call, make_ledger
from ledger_kit import MORE

from fact_extractor.chat.conflict_runner import ConflictRunner, choice_of
from fact_extractor.chat.conflict_spec import Answer
from fact_extractor.llm import ChatEvent
from fact_extractor.llm.scripted import ChatCall
from fact_extractor.summaries import card_results as cr

sys.path.insert(0, str(Path(__file__).resolve().parent))
OPTIONS = [{"label": "Use March 3", "text": "Bids due March 3", "changes": [{"op": "delete", "fact_id": "f_d3"}]},
           {"label": "Keep both", "text": "", "changes": []}]
EDIT = call("edit_fact", "c1", fact_id="f_d2", text="Bids due March 3", reason="decision", values_removed=True)
CITES_D3 = "Questions are due March 1 [f_d3]."
CITES_D2 = "Bids are due March 5 [f_d2]."


class BothChat(CardChat):
    """Plays the cards as `CardChat` does, and a conflict run: the edit of f_d2, then a closing line."""

    async def stream(self, messages, tools, **kw):  # type: ignore[no-untyped-def,override]
        if str(next(m["content"] for m in messages if m["role"] == "user")).startswith("Conflict "):
            self.chat_calls.append(ChatCall(tuple(messages), tuple(tools), kw.get("cache_key"), kw.get("allow_tools", True), kw.get("effort")))
            yield "Changed [f_d2].\nAPPLIED" if messages[-1]["role"] == "tool" else EDIT
            return
        async for item in super().stream(messages, tools, **kw):
            yield item


def card_answers(ledger, **by_card: str) -> dict[str, str]:
    return {cr.card_of(ledger.bid, i).prompt: a for i, a in by_card.items()}


async def written(runner, ledger, model):  # type: ignore[no-untyped-def]
    runner.queue(ledger.bid, ["buyer", "dates"], "after_read")
    await runner.wait_idle()
    assert runner.stale_cards(ledger.bid) == {}
    return len(model.written)


def raised(ledger):  # type: ignore[no-untyped-def]
    return ledger.raise_conflict("Two due dates", "They differ.", ["f_d1", "f_d2"], options=OPTIONS, source="chat")["id"]


async def test_an_answer_queues_the_cards_it_made_stale_once_with_the_reason_and_the_conflict(tmp_path):
    ledger = make_ledger(tmp_path, MORE)
    model = CardChat(card_answers(ledger, buyer=CITES_D3))
    runner = runner_over(ledger, model)
    await written(runner, ledger, model)
    cid = raised(ledger)
    assert runner.queue_after_conflict(ledger.bid, cid) == []  # nothing changed yet
    ledger.resolve(cid, None, None, options=[0], source="ui")  # deletes f_d3, which the buyer card cites
    assert runner.queue_after_conflict(ledger.bid, cid) == ["buyer"]
    assert runner.status(ledger.bid, "buyer") in (("queued", "conflict_answered"), ("running", "conflict_answered"))
    assert runner.rewriting(ledger.bid, cid) == ["buyer"]
    assert runner.queue_after_conflict(ledger.bid, cid) == []  # already waiting: not queued a second time
    await runner.wait_idle()
    result = cr.read_result(ledger.bid, "buyer")
    assert (result.reason, result.conflict_id, result.conflict_title) == ("conflict_answered", cid, "Two due dates")
    assert cr.read_result(ledger.bid, "dates").conflict_id == "" and runner.rewriting(ledger.bid, cid) == []


async def test_the_debounced_pass_after_an_answer_does_not_queue_the_same_cards_again(tmp_path):
    ledger = make_ledger(tmp_path, MORE)
    model = CardChat(card_answers(ledger, buyer=CITES_D3))
    runner = runner_over(ledger, model, debounce=0.05)
    before = await written(runner, ledger, model)
    cid = raised(ledger)
    ledger.resolve(cid, None, None, options=[0], source="ui")
    runner.notify_change(ledger.bid)  # what the answer route does first
    runner.queue_after_conflict(ledger.bid, cid)
    await asyncio.sleep(0.2)  # the debounce ends while, or after, the card is written
    await runner.wait_idle()
    assert len(model.written) == before + 1 and cr.read_result(ledger.bid, "buyer").reason == "conflict_answered"


async def test_a_run_that_wrote_queues_the_cards_that_went_stale(tmp_path):
    ledger = make_ledger(tmp_path, MORE)
    model = BothChat(card_answers(ledger, buyer=CITES_D2))
    runner = runner_over(ledger, model)
    await written(runner, ledger, model)
    conflicts = ConflictRunner(lambda bid: ledger, agent_of(model), on_written=runner.queue_after_conflict)
    cid = raised(ledger)
    ledger.resolve(cid, None, "Both say March 3 now.", options=[1], source="ui", run="run_1")  # "Keep both" changes nothing itself
    assert runner.queue_after_conflict(ledger.bid, cid) == []
    conflicts.start(ledger.bid, cid, Answer([1], "Both say March 3 now.", choice_of(ledger, "run_1"), "run_1"))
    await conflicts.wait_idle()
    await runner.wait_idle()
    result = cr.read_result(ledger.bid, "buyer")  # the run edited f_d2, which the buyer card cites
    assert (result.reason, result.conflict_id) == ("conflict_answered", cid)
    assert cr.read_result(ledger.bid, "dates").reason == "after_read"


async def test_taking_the_answer_back_queues_the_cards_that_went_stale_again(tmp_path):
    ledger = make_ledger(tmp_path, MORE)
    model = CardChat(card_answers(ledger, buyer=CITES_D3))
    runner = runner_over(ledger, model)
    await written(runner, ledger, model)
    cid = raised(ledger)
    ledger.resolve(cid, None, None, options=[0], source="ui")
    runner.queue_after_conflict(ledger.bid, cid)
    await runner.wait_idle()
    ledger.reopen(cid, source="ui")  # f_d3 is back
    assert runner.queue_after_conflict(ledger.bid, cid) == ["buyer"]
    await runner.wait_idle()
    assert cr.read_result(ledger.bid, "buyer").conflict_id == cid and runner.stale_cards(ledger.bid) == {}
