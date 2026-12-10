"""The card runner (chat/card_runner.py): queue, limits, the first card alone, the saved result and its hash, staleness, the debounce,
the mirror card refused, a cancel and the log line. The model is scripted."""

import asyncio
import logging

import pytest
from cardkit import ANSWER, CardChat, agent_of, runner_over
from ledger_kit import make_ledger
from ledger_kit import MORE

from fact_extractor.chat.card_runner import CardRunner, log_to_stderr
from fact_extractor.ledger import BadRequest
from fact_extractor.summaries import card_results as cr
from fact_extractor.summaries.card_defs import SYSTEM_IDS


def prompt_of(ledger, card_id: str) -> str:
    return cr.card_of(ledger.bid, card_id).prompt


async def test_a_queued_card_is_written_and_its_result_saved_with_the_hash_it_is_stale_by(tmp_path, caplog):
    ledger = make_ledger(tmp_path, MORE)
    model = CardChat({prompt_of(ledger, "buyer"): "The buyer is the County [f_b1]. Due in 2027 [f_d1]."})
    runner = runner_over(ledger, model)
    with caplog.at_level(logging.INFO, logger="fact_extractor.cards"):
        assert runner.queue(ledger.bid, ["buyer"], "by_hand") == ["buyer"]
        assert runner.status(ledger.bid, "buyer") == ("running", "by_hand")
        await runner.wait_idle()
    result = cr.read_result(ledger.bid, "buyer")
    assert result is not None and result.answer.startswith("The buyer is the County") and result.error == ""
    assert result.cited == ("f_b1", "f_d1") and result.reason == "by_hand" and result.log == "cards/buyer.jsonl"
    assert result.hash == result.inputs.digest() and set(result.inputs.facts) == {"f_b1", "f_d1"} and result.started_at and result.finished_at
    assert result.unchecked == (result.answer,)  # 2027 is in no cited fact: the line is listed as not verified
    assert (ledger.bid.folder / "cards" / "buyer.jsonl").is_file()
    assert runner.status(ledger.bid, "buyer") is None and not runner.busy(ledger.bid)
    lines = [r.getMessage() for r in caplog.records if r.name == "fact_extractor.cards"]
    assert lines == [f"card bid={ledger.bid.bid_id} card=buyer reason=by_hand state={s}" for s in ("queued", "running", "done")]


async def test_a_card_already_queued_or_running_is_left_as_it_is(tmp_path):
    ledger = make_ledger(tmp_path, MORE)
    runner = runner_over(ledger, CardChat())
    assert runner.queue(ledger.bid, ["buyer", "dates", "buyer"], "by_hand") == ["buyer", "dates"]
    assert runner.queue(ledger.bid, ["buyer", "gates"], "added") == ["gates"]
    await runner.wait_idle()
    assert {i: r.reason for i, r in cr.read_all(ledger.bid).items()} == {"buyer": "by_hand", "dates": "by_hand", "gates": "added"}


async def test_a_card_the_bid_does_not_have_and_the_mirror_card_are_refused_and_nothing_is_queued(tmp_path):
    ledger = make_ledger(tmp_path, MORE)
    runner = runner_over(ledger, CardChat())
    with pytest.raises(BadRequest, match="no card 'nope'; its cards are buyer"):
        runner.queue(ledger.bid, ["buyer", "nope"], "by_hand")
    with pytest.raises(BadRequest, match="card 'outline' is drawn from the bid's latest outline and is never written"):
        runner.queue(ledger.bid, ["buyer", "outline"], "by_hand")
    assert not runner.busy(ledger.bid) and cr.read_all(ledger.bid) == {}


async def test_three_cards_run_at_once_for_a_bid_and_the_rest_wait(tmp_path):
    ledger = make_ledger(tmp_path, MORE)
    model = CardChat()
    gates = {prompt_of(ledger, i): asyncio.Event() for i in SYSTEM_IDS}
    model.answer_gates.update(gates)
    runner = runner_over(ledger, model)
    runner.queue(ledger.bid, SYSTEM_IDS, "after_read")
    for _ in range(60):
        await asyncio.sleep(0)
    assert [runner.status(ledger.bid, i)[0] for i in SYSTEM_IDS] == ["running"] * 3 + ["queued"] * 5
    assert len(model.written) == 3
    for gate in gates.values():
        gate.set()
    await runner.wait_idle()
    assert model.most_active == 3 and len(cr.read_all(ledger.bid)) == 8


async def test_the_first_card_of_a_batch_runs_alone_until_its_first_model_call_returns(tmp_path):
    ledger = make_ledger(tmp_path, MORE)
    model = CardChat()
    first = prompt_of(ledger, "buyer")
    model.plan_gates[first] = asyncio.Event()
    runner = runner_over(ledger, model)
    runner.queue(ledger.bid, ["buyer", "dates", "gates"], "after_read")
    for _ in range(60):
        await asyncio.sleep(0)
    assert model.planned == [first] and runner.status(ledger.bid, "dates") == ("queued", "after_read")  # the others wait for the cache
    model.plan_gates[first].set()
    await runner.wait_idle()
    assert model.planned[0] == first and sorted(model.planned) == sorted(prompt_of(ledger, i) for i in ("buyer", "dates", "gates"))
    assert len(cr.read_all(ledger.bid)) == 3


async def test_a_card_that_fails_before_its_first_call_returns_does_not_hold_the_batch(tmp_path):
    ledger = make_ledger(tmp_path, MORE)
    model = CardChat()

    async def boom(*a, **k):
        raise RuntimeError("down")
        yield  # pragma: no cover

    real = model.stream
    calls = []

    async def stream(messages, tools, **kw):
        calls.append(1)
        if len(calls) == 1:
            async for x in boom():
                yield x
        async for x in real(messages, tools, **kw):
            yield x

    model.stream = stream  # type: ignore[method-assign]
    runner = runner_over(ledger, model)
    runner.queue(ledger.bid, ["buyer", "dates"], "after_read")
    await runner.wait_idle()
    results = cr.read_all(ledger.bid)
    assert "down" in results["buyer"].error and results["dates"].error == "" and results["dates"].answer == ANSWER


async def test_the_limit_across_bids_is_the_setting(tmp_path):
    first, second = make_ledger(tmp_path / "a", MORE), make_ledger(tmp_path / "b", MORE)
    ledgers = {str(led.bid.folder): led for led in (first, second)}
    model = CardChat()
    gates = {prompt_of(first, i): asyncio.Event() for i in ("buyer", "dates")}  # both bids ask the same prompts
    model.answer_gates.update(gates)
    runner = CardRunner(lambda bid: ledgers[str(bid.folder)], agent_of(model), slots=2)
    runner.queue(first.bid, ["buyer", "dates"], "after_read")
    runner.queue(second.bid, ["buyer", "dates"], "after_read")
    for _ in range(80):
        await asyncio.sleep(0)
    running = [runner.status(b, i)[0] for b in (first.bid, second.bid) for i in ("buyer", "dates")]
    assert running.count("running") == 2 and running.count("queued") == 2
    for gate in gates.values():
        gate.set()
    await runner.wait_idle()
    assert model.most_active <= 2 and len(cr.read_all(first.bid)) == 2 and len(cr.read_all(second.bid)) == 2


async def test_a_card_is_stale_when_a_cited_fact_changes_and_not_otherwise(tmp_path):
    ledger = make_ledger(tmp_path, MORE)
    runner = runner_over(ledger, CardChat())
    runner.queue(ledger.bid, ["buyer", "dates"], "after_read")
    await runner.wait_idle()
    assert runner.stale_cards(ledger.bid) == {}
    ledger.edit_fact("f_s1", {"text": "Submit by post"})  # not cited by any card
    assert runner.stale_cards(ledger.bid) == {}
    ledger.edit_fact("f_b1", {"text": "Buyer is the City"})
    stale = runner.stale_cards(ledger.bid)
    assert set(stale) == {"buyer", "dates"} and stale["buyer"].reason == "facts_changed"
    assert stale["buyer"].why == ("1 cited fact changed: f_b1",)


async def test_a_deleted_cited_fact_makes_the_card_stale_and_a_new_prompt_says_so(tmp_path):
    ledger = make_ledger(tmp_path, MORE)
    runner = runner_over(ledger, CardChat())
    runner.queue(ledger.bid, ["buyer", "dates"], "after_read")
    await runner.wait_idle()
    cr.set_prompt(ledger.bid, "dates", "List the dates, estimated ones marked.")
    stale = runner.stale_cards(ledger.bid)
    assert set(stale) == {"dates"} and stale["dates"].reason == "prompt_edited" and stale["dates"].why == ("the card's prompt changed",)
    ledger.delete("f_b1")
    assert set(runner.stale_cards(ledger.bid)) == {"buyer", "dates"}


async def test_a_change_writes_the_stale_cards_again_only_after_the_bid_has_been_quiet(tmp_path):
    ledger = make_ledger(tmp_path, MORE)
    runner = runner_over(ledger, CardChat(), debounce=0.05)
    runner.queue(ledger.bid, ["buyer", "dates"], "after_read")
    await runner.wait_idle()
    before = cr.read_result(ledger.bid, "buyer")
    ledger.edit_fact("f_b1", {"text": "Buyer is the City"})
    runner.notify_change(ledger.bid)
    await asyncio.sleep(0.03)
    runner.notify_change(ledger.bid)  # another change: the wait starts again
    await asyncio.sleep(0.03)
    assert not runner.busy(ledger.bid)  # 0.06 s since the first change, but only 0.03 s since the last
    await asyncio.sleep(0.08)
    await runner.wait_idle()
    after = cr.read_result(ledger.bid, "buyer")
    assert after.run_id != before.run_id and after.reason == "facts_changed" and runner.stale_cards(ledger.bid) == {}


async def test_a_change_to_a_bid_with_no_stale_card_writes_nothing_and_nothing_runs_on_open(tmp_path):
    ledger = make_ledger(tmp_path, MORE)
    model = CardChat()
    runner = runner_over(ledger, model, debounce=0.01)
    runner.notify_change(ledger.bid)  # no card was written yet: nothing is stale
    await asyncio.sleep(0.05)
    assert not runner.busy(ledger.bid) and model.chat_calls == []


async def test_after_read_queues_the_cards_with_no_answer_or_a_stale_one_and_leaves_fresh_ones(tmp_path):
    ledger = make_ledger(tmp_path, MORE)
    runner = runner_over(ledger, CardChat())
    assert runner.queue_after_read(ledger.bid) == list(SYSTEM_IDS)
    await runner.wait_idle()
    assert runner.queue_after_read(ledger.bid) == []  # all fresh: a second read writes none
    ledger.edit_fact("f_b1", {"text": "Buyer is the City"})
    assert runner.queue_after_read(ledger.bid) == list(SYSTEM_IDS)  # every answer cites f_b1
    await runner.wait_idle()
    assert {r.reason for r in cr.read_all(ledger.bid).values()} == {"after_read"}


async def test_a_failed_run_keeps_the_earlier_answer_and_shows_the_error(tmp_path):
    ledger = make_ledger(tmp_path, MORE)
    model = CardChat()
    runner = runner_over(ledger, model)
    runner.queue(ledger.bid, ["buyer"], "by_hand")
    await runner.wait_idle()
    good = cr.read_result(ledger.bid, "buyer")

    async def down(messages, tools, **kw):
        raise RuntimeError("model down")
        yield  # pragma: no cover

    model.stream = down  # type: ignore[method-assign]
    runner.queue(ledger.bid, ["buyer"], "by_hand")
    await runner.wait_idle()
    bad = cr.read_result(ledger.bid, "buyer")
    assert "model down" in bad.error and bad.answer == good.answer and bad.hash == good.hash
    assert runner.stale_cards(ledger.bid) == {}  # a failed card is not written again on its own


async def test_cancelling_a_bid_stops_its_running_cards_and_saves_nothing(tmp_path, caplog):
    ledger = make_ledger(tmp_path, MORE)
    model = CardChat()
    model.answer_gates[prompt_of(ledger, "buyer")] = asyncio.Event()
    runner = runner_over(ledger, model)
    runner.queue(ledger.bid, ["buyer", "dates"], "by_hand")
    for _ in range(60):
        await asyncio.sleep(0)
    with caplog.at_level(logging.INFO, logger="fact_extractor.cards"):
        await runner.stop(ledger.bid)
    assert not runner.busy(ledger.bid) and runner.status(ledger.bid, "buyer") is None
    assert cr.read_result(ledger.bid, "buyer") is None
    assert any("card=buyer" in r.getMessage() and r.getMessage().endswith("state=cancelled") for r in caplog.records)


def test_the_card_log_goes_to_stderr_once(capsys):
    log_to_stderr()
    log_to_stderr()
    logging.getLogger("fact_extractor.cards").info("card bid=b card=buyer reason=by_hand state=done")
    assert capsys.readouterr().err == "card bid=b card=buyer reason=by_hand state=done\n"
