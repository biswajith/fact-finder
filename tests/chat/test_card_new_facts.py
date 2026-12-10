"""Which cards a fact the team added is written again for (chat/card_new_facts.py, run by the card runner's quiet pass). The Decisions
client is scripted; no model is called."""

import asyncio
from dataclasses import replace

from cardkit import CardChat, agent_of
from ledger_kit import make_ledger
from ledger_kit import MORE

from fact_extractor.chat import card_new_facts as nf
from fact_extractor.chat.card_runner import CardRunner
from fact_extractor.ledger import entries
from fact_extractor.llm import CallFailed, DecisionCall, Predicted
from fact_extractor.store import read_jsonl
from fact_extractor.summaries import card_results as cr
from fact_extractor.text.templates import fill

LONG_AGO = "2020-01-01T00:00:00Z"


class FakeDecisions:
    """A DecisionsClient: answers each question with the probability `by_card` gives for its key (0.05 otherwise), raises `fail`
    when set, and waits for `gate` when set. Every request is kept."""

    def __init__(self, by_card=None, fail=None, gate=None):
        self.by_card, self.fail, self.gate, self.requests = by_card or {}, fail, gate, []

    async def predicates(self, inputs, questions):
        self.requests.append({"input": list(inputs), "questions": dict(questions)})
        if self.gate is not None:
            await self.gate.wait()
        if self.fail:
            raise self.fail
        return Predicted({k: self.by_card.get(k, 0.05) for k in questions}, DecisionCall("gpt-6-luna", 0.25, 300, 7))


def runner_for(ledger, model, decisions):
    return CardRunner(lambda bid: ledger, agent_of(model), debounce=0.01, decisions=decisions)


async def written(tmp_path, decisions, answers=None):
    """A bid whose buyer and dates cards are written, and a runner that asks `decisions`."""
    ledger = make_ledger(tmp_path, MORE)
    runner = runner_for(ledger, CardChat(answers), decisions)
    runner.queue(ledger.bid, ["buyer", "dates"], "by_hand")
    await runner.wait_idle()
    return ledger, runner


async def quiet(runner, bid):
    """Notify a change and wait until the debounce has run and any request about new facts has ended; then until the cards it queued ended."""
    runner.notify_change(bid)
    for _ in range(300):
        await asyncio.sleep(0.01)
        st = runner._peek(bid)
        if st.timer is None and (st.judging is None or st.judging.done()):
            break
    else:
        raise AssertionError("the quiet pass did not finish")
    await runner.wait_idle()


def lines(ledger):
    return read_jsonl(ledger.bid.folder / nf.LOG)


def new_fact(ledger, words="Late questions are accepted until March 3"):
    return ledger.add({"text": words, "category": "D"})["fact_id"]


async def test_a_fact_added_after_a_card_was_written_queues_the_cards_it_belongs_in(tmp_path):
    decisions = FakeDecisions({"buyer": 0.9, "dates": 0.1})
    ledger, runner = await written(tmp_path, decisions)
    fid = new_fact(ledger)
    await quiet(runner, ledger.bid)
    results = cr.read_all(ledger.bid)
    assert results["buyer"].reason == "facts_added" and results["dates"].reason == "by_hand"
    [line] = lines(ledger)
    assert line["facts"] == [fid] and line["cards"] == {"buyer": 0.9, "dates": 0.1} and line["queued"] == ["buyer"]
    assert line["threshold"] == nf.REWRITE_AT and line["error"] == ""
    assert line["call"] == {"model": "gpt-6-luna", "seconds": 0.25, "input_tokens": 300, "output_tokens": 7}
    assert len(decisions.requests) == 1 and set(decisions.requests[0]["questions"]) == {"buyer", "dates"}


async def test_a_card_answered_no_is_not_asked_about_the_same_fact_again(tmp_path):
    decisions = FakeDecisions({"buyer": 0.9, "dates": 0.1})
    ledger, runner = await written(tmp_path, decisions)
    new_fact(ledger)
    await quiet(runner, ledger.bid)
    await quiet(runner, ledger.bid)
    assert len(decisions.requests) == 1 and len(lines(ledger)) == 1


async def test_a_second_new_fact_is_asked_about_alone(tmp_path):
    decisions = FakeDecisions({"buyer": 0.9, "dates": 0.1})
    ledger, runner = await written(tmp_path, decisions)
    first = new_fact(ledger)
    await quiet(runner, ledger.bid)
    second = new_fact(ledger, "A site visit is optional")
    await quiet(runner, ledger.bid)
    assert len(decisions.requests) == 2
    asked = decisions.requests[1]["input"]
    assert len(asked) == 1 and second in asked[0] and first not in asked[0]
    assert asked[0].startswith(f"NEW FACT {second} (date): A site visit is optional")


async def test_a_fact_the_answer_cites_or_that_was_there_before_it_was_written_is_not_asked_about(tmp_path, monkeypatch):
    ledger = make_ledger(tmp_path, MORE)
    monkeypatch.setattr(entries, "now", lambda: LONG_AGO)
    old = new_fact(ledger, "An old note")
    monkeypatch.undo()
    decisions = FakeDecisions({"buyer": 0.9, "dates": 0.9})
    runner = runner_for(ledger, CardChat(), decisions)
    runner.queue(ledger.bid, ["buyer", "dates"], "by_hand")
    await runner.wait_idle()
    await quiet(runner, ledger.bid)
    assert decisions.requests == []  # added before the answers were written
    card, result = cr.card_of(ledger.bid, "buyer"), cr.read_result(ledger.bid, "buyer")
    cited = new_fact(ledger, "Proposals are opened in public")
    added = nf.added_facts(ledger)
    assert set(added) == {old, cited} and nf.waiting(card, result, added, judged=set()) == [cited]
    assert nf.waiting(card, replace(result, cited=(*result.cited, cited)), added, judged=set()) == []  # the answer cites it
    assert nf.waiting(card, result, added, judged={cited}) == []  # a request answered for it already


async def test_a_stale_card_is_written_again_for_its_changed_fact_and_is_not_asked_about(tmp_path):
    decisions = FakeDecisions()
    dates = cr.card_of(make_ledger(tmp_path / "x", MORE).bid, "dates").prompt
    ledger, runner = await written(tmp_path, decisions, {dates: "Due [f_d1]."})
    ledger.edit_fact("f_b1", {"text": "Buyer is the City"})
    new_fact(ledger)
    await quiet(runner, ledger.bid)
    results = cr.read_all(ledger.bid)
    assert results["buyer"].reason == "facts_changed" and results["dates"].reason == "by_hand"
    assert len(decisions.requests) == 1 and set(decisions.requests[0]["questions"]) == {"dates"}


async def test_without_a_decisions_client_nothing_is_asked_and_nothing_queued(tmp_path):
    ledger, runner = await written(tmp_path, None)
    new_fact(ledger)
    await quiet(runner, ledger.bid)
    assert {r.reason for r in cr.read_all(ledger.bid).values()} == {"by_hand"} and not (ledger.bid.folder / nf.LOG).exists()


async def test_a_failed_request_queues_nothing_keeps_the_error_and_is_asked_again(tmp_path):
    decisions = FakeDecisions({"buyer": 0.9}, fail=CallFailed("the service is down"))
    ledger, runner = await written(tmp_path, decisions)
    fid = new_fact(ledger)
    await quiet(runner, ledger.bid)
    [line] = lines(ledger)
    assert "the service is down" in line["error"] and line["cards"] == {} and line["queued"] == [] and line["facts"] == [fid]
    assert {r.reason for r in cr.read_all(ledger.bid).values()} == {"by_hand"}
    decisions.fail = None
    await quiet(runner, ledger.bid)
    assert len(decisions.requests) == 2 and cr.read_result(ledger.bid, "buyer").reason == "facts_added"
    assert [bool(x["error"]) for x in lines(ledger)] == [True, False]


async def test_an_undone_or_deleted_added_fact_is_not_asked_about(tmp_path):
    decisions = FakeDecisions({"buyer": 0.9})
    ledger, runner = await written(tmp_path, decisions)
    deleted = new_fact(ledger, "A fact the team then deleted")
    ledger.delete(deleted)
    undone = ledger.add({"text": "A fact the team then took back", "category": "D"})
    ledger.undo(undone["corrections"][0])
    assert nf.added_facts(ledger) == {}
    await quiet(runner, ledger.bid)
    assert decisions.requests == []


async def test_stopping_the_bid_while_a_request_is_out_ends_it_and_keeps_nothing(tmp_path):
    gate = asyncio.Event()
    decisions = FakeDecisions({"buyer": 0.9}, gate=gate)
    ledger, runner = await written(tmp_path, decisions)
    new_fact(ledger)
    runner.notify_change(ledger.bid)
    for _ in range(300):
        await asyncio.sleep(0.01)
        if decisions.requests:
            break
    assert len(decisions.requests) == 1
    task = runner._peek(ledger.bid).judging
    await runner.stop(ledger.bid)
    assert task.cancelled() and not (ledger.bid.folder / nf.LOG).exists()


def test_the_instructions_name_the_card_and_its_request():
    said = fill(nf.INSTRUCTIONS, title="Key dates", prompt="List every deadline with its date.")
    assert "Card: Key dates" in said and "Request: List every deadline with its date." in said and "{" not in said
