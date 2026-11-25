"""The executor (extract/calls.py): warm-up, parallelism, the coverage re-ask, statuses, the call log."""

import asyncio

import pytest
from conftest import ScriptedClient, task_name
from kit import FAST, LABELS, RFP, doc, ids_of, run  # noqa: F401

from fact_extractor.domain.usage import Usage
from fact_extractor.extract import CallSpec, Config, Executor
from fact_extractor.extract import label as label_mod
from fact_extractor.extract.calls import ask, has_end
from fact_extractor.llm import CallFailed, CallLog, RateLimited, Request, Response, Scripted

ONE = Config(backoff_base=0, warmup_timeout=1, votes=1, statements=False, check=False, xref=False)


def label_handler(answers):
    """LABEL answers taken in turn from `answers` (functions of the ids); other tasks complete."""
    it = iter(answers)

    def handler(req):
        kind = task_name(req)
        if kind in ("CHECK", "GROUP", "BRIEF"):
            return "END|0\n"
        ids = ids_of(req)
        if kind == "STATE":
            return "\n".join(f"{i}|-" for i in ids) + f"\nEND|{len(ids)}\n"
        return next(it)(ids)

    return handler


def full(ids):
    return "\n".join(f"{i}|{LABELS.get(i, '-')}" for i in ids) + f"\nEND|{len(ids)}\n"


def short(n):
    """The first n units, then the model's own notes instead of labels, and no END line."""
    return lambda ids: "\n".join(f"{i}|{LABELS.get(i, '-')}" for i in ids[:n]) + "\nNo brackets. flags. p1.3 dates issue and due; D\n"


async def test_an_incomplete_answer_is_asked_again(doc):
    res = await run(doc, ScriptedClient(label_handler([short(3), full])), ONE)
    (call,) = res.report["calls"]
    assert call["status"] == "retried" and call["retries"] == 1 and "answered 3 of 15 units, no END line" in call["log"][0]  # names both faults
    assert res.report["incomplete_calls"] == [] and res.report["retried_calls"] == ["LABEL1#1"]
    assert res.report["units_unanswered_votes"] == 0
    assert len(res.facts) == len(LABELS) - 1  # with one vote, the short answer alone would have lost most units


async def test_still_incomplete_keeps_the_fuller_answer_and_says_so(doc):
    res = await run(doc, ScriptedClient(label_handler([short(9), short(4)])), ONE)
    (call,) = res.report["calls"]
    assert call["status"] == "incomplete" and "covering 9 of 15 units" in call["log"][-1]
    assert res.report["incomplete_calls"] == ["LABEL1#1"] and res.report["failed_calls"] == []
    assert res.report["units_unanswered_votes"] == 6
    assert {row["id"] for row in res.labels if row["votes"] == ["?"]} == set(list(doc.anchors)[9:])
    # An error on the retry does not throw away the lines the first answer did give.
    res = await run(doc, ScriptedClient(label_handler([short(9), lambda ids: CallFailed("boom"), lambda ids: CallFailed("boom")])), ONE)
    assert res.report["calls"][0]["status"] == "incomplete" and res.report["units_unanswered_votes"] == 6


async def test_all_units_answered_without_end_is_accepted_and_logged(doc):
    no_end = lambda ids: "\n".join(f"{i}|{LABELS.get(i, '-')}" for i in ids) + "\n"  # noqa: E731
    res = await run(doc, ScriptedClient(label_handler([no_end])), ONE)
    (call,) = res.report["calls"]
    assert call["status"] == "ok" and call["retries"] == 0 and call["log"] == ["every unit answered, but no END line"]
    assert has_end("x\n end|3 \n") and not has_end("p1.1|R\nTHE END")


async def test_a_cut_answer_is_not_asked_again_and_keeps_its_lines(doc):
    client = Scripted(default=label_handler([full]), truncate_at=60)
    res = await run(doc, client, ONE)
    (call,) = res.report["calls"]
    assert call["status"] == "partial" and call["retries"] == 0 and call["lines"] >= 1
    assert res.report["cut_calls"] == ["LABEL1#1"] and len(client.requests) == 1


async def test_a_call_that_fails_gives_an_empty_answer_and_never_raises():
    calls = []

    def handler(req):
        calls.append(1)
        return CallFailed("down")

    ex = Executor(ScriptedClient(handler), ONE, system="s", document="d")
    out = await ex.run(CallSpec("X", "label", "TASK X", 100))
    assert out.text == "" and out.record.status == "failed" and "call failed: down" in out.record.log[-1]
    assert out.record.retries == 2 and len(calls) == 2  # an error is retried once (llm.retry)


async def test_a_rate_limit_is_retried_with_backoff_then_the_call_goes_through():
    answers = iter([RateLimited(), RateLimited(), "ok"])
    ex = Executor(ScriptedClient(lambda r: next(answers)), ONE, system="s", document="d")
    out = await ex.run(CallSpec("X", "label", "TASK X", 100))
    assert out.text == "ok" and out.record.status == "retried" and out.record.retries == 2


async def test_too_many_rate_limits_fail_the_call():
    cfg = Config(backoff_base=0, rate_limit_retries=2)
    ex = Executor(ScriptedClient(lambda r: RateLimited()), cfg, system="s", document="d")
    out = await ex.run(CallSpec("X", "label", "TASK X", 100))
    assert out.record.status == "failed" and "rate limited too many times" in out.record.log[-1]


async def test_a_timeout_counts_as_an_error():
    class Slow:
        async def complete(self, request, on_text):
            await asyncio.sleep(5)

    ex = Executor(Slow(), Config(call_timeout=0.01, backoff_base=0), system="s", document="d")
    out = await ex.run(CallSpec("X", "label", "TASK X", 100))
    assert out.record.status == "failed" and out.record.retries == 2


class Gate:
    """A model that records how many calls are in flight, and holds the first call until told."""

    def __init__(self, hold_first: float = 0.0) -> None:
        self.live = self.peak = 0
        self.order: list[str] = []
        self.hold_first = hold_first

    async def complete(self, request, on_text):
        self.live += 1
        self.peak = max(self.peak, self.live)
        self.order.append(request.task.split("\n", 1)[0])
        if len(self.order) == 1:
            await asyncio.sleep(self.hold_first)
            on_text("hello")
        await asyncio.sleep(0.01)
        self.live -= 1
        return Response("END|0\n", False, Usage(10, 0, 2))


def specs(n):
    return [CallSpec(f"C{i}", "check", f"TASK C{i}", 100) for i in range(n)]


async def test_the_first_call_goes_alone_until_it_streams_then_the_rest_run_together():
    gate = Gate(hold_first=0.05)
    ex = Executor(gate, Config(warmup_timeout=1), system="s", document="d")
    seen_when_first_streamed = []
    orig = gate.complete

    async def spy(request, on_text):
        if not gate.order:
            def seen(text):
                seen_when_first_streamed.append(len(gate.order))
                on_text(text)
            return await orig(request, seen)
        return await orig(request, on_text)

    gate.complete = spy  # type: ignore[method-assign]
    out = await ex.run_round(specs(6))
    assert seen_when_first_streamed == [1]  # nobody else had started when the first call streamed
    assert gate.peak >= 4 and len(out) == 6 and [o.record.name for o in out] == [f"C{i}" for i in range(6)]


async def test_the_warm_up_gives_up_after_its_timeout():
    gate = Gate(hold_first=0.3)
    ex = Executor(gate, Config(warmup_timeout=0.05), system="s", document="d")
    await ex.run_round(specs(4))
    assert gate.peak >= 3  # the rest did not wait for the slow first call


async def test_no_more_than_max_parallel_calls_run_at_once():
    gate = Gate()
    ex = Executor(gate, Config(max_parallel=3, warmup_timeout=1), system="s", document="d")
    await ex.run_round(specs(12))
    assert gate.peak == 3
    assert sum(r.queue_seconds > 0 for r in ex.records) >= 1  # a call that waited for a slot says so


async def test_every_call_is_written_to_the_call_log():
    log = CallLog()
    ex = Executor(ScriptedClient(lambda r: "END|0\n"), ONE, system="s", document="d", model="gpt-6-luna", log=log)
    await ex.run_round([CallSpec("CHECK", "check", "TASK CHECK", 100), CallSpec("XREF", "xref", "TASK XREF", 100)])
    assert sorted(e.purpose for e in log.entries) == ["CHECK", "XREF"] and all(e.model == "gpt-6-luna" and not e.error for e in log.entries)
    assert log.totals().input_tokens > 0
    failing = CallLog()
    ex = Executor(ScriptedClient(lambda r: CallFailed("x")), ONE, system="s", document="d", log=failing)
    await ex.run(CallSpec("CHECK", "check", "TASK CHECK", 100))
    assert [e.purpose for e in failing.failed()] == ["CHECK", "CHECK"] and "CallFailed" in failing.entries[0].error


async def test_a_call_about_other_things_has_its_own_system_and_no_document():
    client = ScriptedClient(lambda r: "END|0\n")
    ex = Executor(client, ONE, system="the document's system", document="the document", cache_key="k")
    await ex.run(CallSpec("GROUP.R", "group", "TASK GROUP", 100, system="its own"))
    await ex.run(CallSpec("CHECK", "check", "TASK CHECK", 100, effort="medium"))
    first, second = client.requests
    assert (first.system, first.document, first.cache_key) == ("its own", "", None)
    assert (second.system, second.document, second.cache_key, second.effort) == ("the document's system", "the document", "k", "medium")


async def test_a_spec_without_a_cover_function_has_no_coverage_to_check():
    client = ScriptedClient(lambda r: "not what was asked")
    ex = Executor(client, ONE, system="s", document="d")
    out = await ex.run(CallSpec("X", "label", "TASK X", 100, units=("a", "b")))
    assert out.record.status == "ok" and len(client.requests) == 1


async def test_a_spec_with_a_cover_function_asks_again_once_for_the_units_it_missed():
    client = ScriptedClient(lambda r: "a|R\n")
    cover = lambda text, units: sum(f"{u}|" in text for u in units)  # noqa: E731
    ex = Executor(client, ONE, system="s", document="d")
    out = await ex.run(CallSpec("X", "label", "TASK X", 100, units=("a", "b"), cover=cover))
    assert out.record.status == "incomplete" and len(client.requests) == 2 and out.text == "a|R\n"


async def test_ask_is_one_small_call_retried_once():
    ok = ScriptedClient(lambda r: "answer")
    assert await ask(ok, Request("s", "d", "t")) == "answer"
    bad = ScriptedClient(lambda r: CallFailed("down"))
    assert await ask(bad, Request("s", "d", "t")) is None and len(bad.requests) == 2
