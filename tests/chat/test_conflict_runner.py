"""The conflict-decision runner (chat/conflict_runner.py, chat/conflict_runs.py): when an answer starts a run, the run's record and its
statuses, what the run writes and the take back, one run at a time for a bid, a run cut off by a restart, and the closing lines. The
model is scripted."""

import asyncio
import json

from chatkit import ScriptedChat, call, with_unit, UNIT
from ledger_kit import make_ledger
from ledger_kit import cite, fact
from test_chat_values import keyed

from fact_extractor.bid import keys as K
from fact_extractor.bid.conflicts import conflict_json

from fact_extractor.chat import Agent
from fact_extractor.chat import conflict_runs as cr
from fact_extractor.chat.conflict_runner import ConflictRunner, choice_of, in_force, live_choices, wants_run
from fact_extractor.chat.conflict_spec import CONFLICT_ROUNDS, TAKEN_BACK, Answer
from fact_extractor.chat.holder import ModelHolder
from fact_extractor.llm import Scripted
from fact_extractor.llm.scripted import ChatCall
from fact_extractor.settings import Settings

FACTS = [
    fact("f_a", "S", "Proposals are due on 3 March", [cite("p1.1", 1, "Proposals are due on 3 March.")]),
    fact("f_b", "S", "The schedule closes the bid on 10 March", [cite("p2.1", 2, "Bids close 10 March.")]),
    fact("f_c", "S", "Questions are due on 1 March", [cite("p3.1", 3, "Questions by 1 March.")]),
    fact("f_d", "S", "Questions close on 2 March", [cite("p4.1", 4, "Questions close 2 March.")]),
]
USE_A = {"label": "Use 3 March", "text": "Proposals are due on 3 March", "changes": [{"op": "delete", "fact_id": "f_b"}]}
KEEP = {"label": "Keep both", "text": "", "changes": []}
ASK = {"label": "Ask the buyer", "text": "", "changes": [], "question": True}
EDIT_B = call("edit_fact", "c1", fact_id="f_b", text="The schedule closes the bid on 3 March", reason="decision", values_removed=True)
SETTINGS = Settings()  # the compose step is on: the run must not use it


class Gated(ScriptedChat):
    """A scripted chat whose first call waits until the test lets it go."""

    def __init__(self, *turns) -> None:  # type: ignore[no-untyped-def]
        super().__init__(*turns)
        self.go = asyncio.Event()

    async def stream(self, messages, tools, **kw):  # type: ignore[no-untyped-def,override]
        if not self.chat_calls:
            self.chat_calls.append(ChatCall(tuple(messages), tuple(tools), kw.get("cache_key"), kw.get("allow_tools", True), kw.get("effort")))
            await self.go.wait()
            self.chat_calls.pop()
        async for item in super().stream(messages, tools, **kw):
            yield item


def runner_for(ledger, model) -> ConflictRunner:  # type: ignore[no-untyped-def]
    return ConflictRunner(lambda bid: ledger, lambda led: Agent(led, ModelHolder(Scripted()), model, settings=SETTINGS))


def raised(ledger, title="Two due dates", ids=("f_a", "f_b"), options=(USE_A, KEEP)):  # type: ignore[no-untyped-def]
    return ledger.raise_conflict(title, "The dates differ.", list(ids), options=list(options), source="chat")


def answered(ledger, conflict, picks, words, run_id):  # type: ignore[no-untyped-def]
    """What the answer route does: record the answer (its own changes first), tagged with the run's ID; the Answer a run is started with."""
    ledger.resolve(conflict["id"], None, words, options=picks, source="ui", run=run_id)
    return Answer(picks, words, choice_of(ledger, run_id), run_id)


async def settle(model, calls: int) -> None:
    for _ in range(500):
        if len(model.chat_calls) >= calls:
            return
        await asyncio.sleep(0.001)
    raise AssertionError(f"the model was called {len(model.chat_calls)} times, not {calls}")


def test_a_run_starts_for_own_words_and_for_a_pick_with_changes_and_for_nothing_else():
    c = {"options": [USE_A, KEEP, ASK, {"label": "Use the first", "changes": [], "citation": {"id": "p1.1"}}]}
    assert wants_run(c, [], "Use 10 March everywhere.") and wants_run(c, [1], "And fix the schedule.")
    assert wants_run(c, [0], None) and wants_run(c, [0], "   ") and wants_run(c, [3], None)  # a pick with changes, or one that names the winning citation
    assert not wants_run(c, [1], None) and not wants_run(c, [1], "  ")  # "Keep both" changes nothing
    assert not wants_run(c, [2], None) and not wants_run(c, [2], "but check with them")  # "Ask the buyer" stands alone
    assert not wants_run(c, [], None) and not wants_run(c, [9], None)


async def test_own_words_run_the_agent_and_the_record_follows_it_to_applied(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    c = raised(ledger)
    model = ScriptedChat([call("search", "c0", query="due")], [EDIT_B], ["Changed [f_b].\nAPPLIED"])
    runner = runner_for(ledger, model)
    answer = answered(ledger, c, [], "The schedule must say 3 March too.", "run_1")
    assert runner.start(ledger.bid, c["id"], answer) == "run_1"
    queued = cr.read(ledger.bid, "run_1")
    assert queued is not None and (queued.status, queued.conflict_id, queued.choice) == ("queued", c["id"], answer.choice) and queued.queued_at
    assert runner.busy(ledger.bid)
    await runner.wait_idle()
    done = cr.read(ledger.bid, "run_1")
    assert done is not None and done.status == "applied" and done.closing == "APPLIED" and done.error == "" and done.reason == ""
    assert len(done.steps) == 2 and all(isinstance(x, str) and x for x in done.steps)
    assert [e["line"] for e in done.entries] == ["Edited fact [f_b]: The schedule closes the bid on 3 March"]
    assert done.entries[0]["id"] == ledger.log()[-1]["id"] and done.started_at and done.finished_at and done.cost >= 0
    assert (ledger.bid.paths.conflict_runs / "run_1.log.jsonl").is_file() and not runner.busy(ledger.bid)
    assert len(model.chat_calls) == 3  # two rounds of tools and the reply: no compose call rewrote the last line
    assert ledger.state().get("f_b")["text"] == "The schedule closes the bid on 3 March"


async def test_a_pick_with_changes_runs_after_the_code_applied_them_and_what_the_run_writes_is_tagged(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    c = raised(ledger)
    model = ScriptedChat([call("edit_fact", "c1", fact_id="f_a", text="Proposals are due on 3 March 2027", reason="decision", values_removed=True)],
                         ["Brought [f_a] into line.\nAPPLIED"])
    runner = runner_for(ledger, model)
    answer = answered(ledger, c, [0], None, "run_2")
    assert ledger.state().get("f_b")["deleted"]  # the pick's own change is already in
    runner.start(ledger.bid, c["id"], answer)
    await runner.wait_idle()
    rec = cr.read(ledger.bid, "run_2")
    assert rec is not None and rec.status == "applied"
    [edit] = [e for e in ledger.log() if e["op"] == "edit"]
    assert (edit["choice"], edit["run"]) == (answer.choice, "run_2") and [e["id"] for e in rec.entries] == [edit["id"]]
    assert "Proposals are due on 3 March" in model.seen[0][-1]["content"] and "The code already deleted fact [f_b]" in model.seen[0][-1]["content"]


async def test_taking_the_answer_back_restores_the_facts_and_removes_what_the_run_added(tmp_path):
    ledger = with_unit(make_ledger(tmp_path, FACTS))
    c = raised(ledger)
    model = ScriptedChat([EDIT_B, call("add_fact", "c2", category="D", text="Proposals close on 3 March at noon", citation_ids=[UNIT]),
                          call("delete_fact", "c3", fact_id="f_a", reason="decision")], ["Done.\nAPPLIED"])
    runner = runner_for(ledger, model)
    runner.start(ledger.bid, c["id"], answered(ledger, c, [], "Make it 3 March, and add the noon cut-off.", "run_3"))
    await runner.wait_idle()
    after = ledger.state()
    assert after.get("f_a")["deleted"] and after.get("f_b")["text"].endswith("3 March") and len(after.visible()) == len(FACTS)  # f_a gone, a fact added
    assert [e["op"] for e in ledger.log() if e["op"] != "resolve"] == ["raise", "edit", "add", "delete"]
    ledger.reopen(c["id"])
    back = ledger.state()
    assert back.get("f_a")["text"] == FACTS[0]["text"] and back.get("f_b")["text"] == FACTS[1]["text"] and len(back.visible()) == len(FACTS)
    assert not any(f["text"].startswith("Proposals close") for f in back.visible()) and not back.get("f_a")["deleted"]


async def test_taking_the_answer_back_during_a_run_cancels_it_and_a_late_write_is_refused(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    c = raised(ledger)
    model = Gated([EDIT_B], ["NOT APPLIED: taken back"])
    runner = runner_for(ledger, model)
    answer = answered(ledger, c, [], "Use 3 March.", "run_4")
    runner.start(ledger.bid, c["id"], answer)
    await settle(model, 1)
    assert cr.read(ledger.bid, "run_4").status == "running"  # type: ignore[union-attr]
    ledger.reopen(c["id"])  # taken back wherever it is done: the guard needs no route
    model.go.set()
    await runner.wait_idle()
    rec = cr.read(ledger.bid, "run_4")
    assert rec is not None and rec.status == "cancelled" and rec.entries == [] and rec.finished_at
    assert [e["op"] for e in ledger.log()] == ["raise", "resolve", "undo"] and not in_force(ledger, answer.choice)
    assert json.loads(model.seen[1][-1]["content"])["error"] == TAKEN_BACK
    assert ledger.state().get("f_b")["text"] == FACTS[1]["text"] and live_choices(ledger) == set()


async def test_cancel_stops_the_running_run_and_drops_a_queued_one_and_a_second_conflict_is_left_alone(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    one, two = raised(ledger), raised(ledger, "Two question dates", ("f_c", "f_d"))
    model = Gated(["APPLIED"])
    runner = runner_for(ledger, model)
    runner.start(ledger.bid, one["id"], answered(ledger, one, [], "First.", "run_5"))
    await settle(model, 1)
    runner.start(ledger.bid, two["id"], answered(ledger, two, [], "Second.", "run_6"))
    assert [cr.read(ledger.bid, i).status for i in ("run_5", "run_6")] == ["running", "queued"]  # type: ignore[union-attr]
    ledger.reopen(one["id"])
    assert await runner.cancel(ledger.bid, one["id"]) == ["run_5"]
    model.go.set()
    await runner.wait_idle()
    assert [cr.read(ledger.bid, i).status for i in ("run_5", "run_6")] == ["cancelled", "applied"]  # type: ignore[union-attr]  # the next one then ran
    three = raised(ledger, "Third", ("f_a", "f_c"))
    runner.start(ledger.bid, three["id"], answered(ledger, three, [], "Third.", "run_7"))
    ledger.reopen(three["id"])
    assert await runner.cancel(ledger.bid, three["id"]) == ["run_7"] and cr.read(ledger.bid, "run_7").status == "cancelled"  # type: ignore[union-attr]
    assert await runner.cancel(ledger.bid, three["id"]) == [] and not runner.busy(ledger.bid)


async def test_one_run_at_a_time_for_a_bid_the_second_waits_in_the_queue(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    one, two = raised(ledger), raised(ledger, "Two question dates", ("f_c", "f_d"))
    model = Gated(["Nothing to change.\nNOT APPLIED: nothing states it"], ["Nothing either.\nAPPLIED"])
    runner = runner_for(ledger, model)
    runner.start(ledger.bid, one["id"], answered(ledger, one, [], "First.", "run_a"))
    runner.start(ledger.bid, two["id"], answered(ledger, two, [], "Second.", "run_b"))
    await settle(model, 1)
    assert [cr.read(ledger.bid, i).status for i in ("run_a", "run_b")] == ["running", "queued"]  # type: ignore[union-attr]
    model.go.set()
    await runner.wait_idle()
    first, second = cr.read(ledger.bid, "run_a"), cr.read(ledger.bid, "run_b")
    assert first is not None and second is not None and first.finished_at <= second.started_at
    assert (first.status, first.reason, first.closing) == ("not_applied", "nothing states it", "NOT APPLIED: nothing states it")
    assert second.status == "applied" and ledger.log()[-1]["op"] != "edit"


async def test_a_run_cut_off_by_a_restart_becomes_failed_and_the_others_are_left(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    for run_id, status in (("run_q", "queued"), ("run_r", "running"), ("run_ok", "applied")):
        cr.save(ledger.bid, cr.RunRecord(run_id, "k_1", "c_1", status, queued_at="2026-12-09T10:00:00Z"))
    assert sorted(cr.interrupt_all(ledger.bid.layout)) == ["run_q", "run_r"]
    seen = {r.run_id: r for r in cr.read_all(ledger.bid)}
    assert (seen["run_q"].status, seen["run_r"].status, seen["run_ok"].status) == ("failed", "failed", "applied")
    assert seen["run_q"].error.startswith("interrupted") and seen["run_q"].finished_at and seen["run_ok"].error == ""


async def test_a_run_that_runs_out_of_rounds_fails_even_when_it_says_applied(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    c = raised(ledger)
    model = ScriptedChat(*[[call("get_fact", f"c{i}", fact_id="f_a")] for i in range(CONFLICT_ROUNDS)], ["APPLIED"])
    runner = runner_for(ledger, model)
    runner.start(ledger.bid, c["id"], answered(ledger, c, [], "Fix it.", "run_r"))
    await runner.wait_idle()
    done = cr.read(ledger.bid, "run_r")
    assert done is not None and done.status == "failed" and done.error == f"Stopped after {CONFLICT_ROUNDS} rounds of tool calls."


async def test_a_closing_line_that_is_not_one_fails_the_run_and_a_not_applied_one_is_a_decline_not_a_failure(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    one, two, three = raised(ledger), raised(ledger, "Two question dates", ("f_c", "f_d")), raised(ledger, "Third", ("f_a", "f_c"))
    model = ScriptedChat(["I changed the schedule."], ["Unclear which date.\nNOT APPLIED: the words do not say which date"], ["APPLIED but wait"])
    runner = runner_for(ledger, model)
    for conflict, run_id in ((one, "run_x"), (two, "run_y"), (three, "run_z")):
        runner.start(ledger.bid, conflict["id"], answered(ledger, conflict, [], "Fix it.", run_id))
        await runner.wait_idle()
    x, y, z = (cr.read(ledger.bid, i) for i in ("run_x", "run_y", "run_z"))
    assert x is not None and y is not None and z is not None
    assert (x.status, x.reason) == ("failed", "") and x.error.startswith("MALFORMED:")
    assert (y.status, y.reason, y.error) == ("not_applied", "the words do not say which date", "")
    assert z.status == "failed" and z.error.startswith("MALFORMED:")


async def test_a_run_that_cannot_start_fails_with_the_error_and_never_takes_the_runner_down(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    one, two = raised(ledger), raised(ledger, "Two question dates", ("f_c", "f_d"))
    broken = ConflictRunner(lambda bid: ledger, lambda led: (_ for _ in ()).throw(RuntimeError("no model")))
    broken.start(ledger.bid, one["id"], answered(ledger, one, [], "One.", "run_e1"))
    broken.start(ledger.bid, two["id"], answered(ledger, two, [], "Two.", "run_e2"))
    await broken.wait_idle()
    assert [(r.status, r.error) for r in cr.read_all(ledger.bid)] == [("failed", "RuntimeError: no model")] * 2


async def test_an_answer_taken_back_while_it_waits_is_cancelled_without_a_model_call(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    one, two = raised(ledger), raised(ledger, "Two question dates", ("f_c", "f_d"))
    model = Gated(["APPLIED"])
    runner = runner_for(ledger, model)
    runner.start(ledger.bid, one["id"], answered(ledger, one, [], "One.", "run_w1"))
    await settle(model, 1)
    runner.start(ledger.bid, two["id"], answered(ledger, two, [], "Two.", "run_w2"))
    ledger.reopen(two["id"])  # without a cancel: the run finds it out when its turn comes
    model.go.set()
    await runner.wait_idle()
    assert cr.read(ledger.bid, "run_w2").status == "cancelled" and len(model.chat_calls) == 1  # type: ignore[union-attr]


def key_bid(tmp_path):  # type: ignore[no-untyped-def]
    """A bid with the key conflict of two buyer values (40 and 60 for one key): the options carry `set_value` changes."""
    facts = [keyed("f_u1", "portal.users", "40"), keyed("f_u2", "portal.users", "60", level=2)]
    ledger = make_ledger(tmp_path, facts, [conflict_json(c) for c in K.key_conflicts(K.values(facts))])
    return ledger, next(c for c in ledger.state().conflicts if c["origin"] == "key")


async def test_words_that_contradict_the_pick_end_not_applied_before_any_model_call(tmp_path):
    ledger, c = key_bid(tmp_path)
    model = ScriptedChat(["APPLIED"])
    runner = runner_for(ledger, model)
    answer = answered(ledger, c, [0], "Actually 60 full users is right, use that number.", "run_x")
    before = len(ledger.log())
    assert runner.start(ledger.bid, c["id"], answer) == "run_x"
    assert not runner.busy(ledger.bid)
    rec = cr.read(ledger.bid, "run_x")
    assert rec is not None and (rec.status, rec.reason, rec.cost, rec.steps, rec.entries, rec.error) == ("not_applied", "the words contradict the pick", 0.0, [], [], "")
    assert rec.finished_at and model.chat_calls == [] and len(ledger.log()) == before  # the run wrote nothing and called nothing
    assert in_force(ledger, answer.choice)  # the answer stands until the customer takes it back


async def test_words_that_repeat_the_pick_or_add_a_note_still_run_the_agent(tmp_path):
    for n, words in enumerate(["Use 40; the other 60 was a draft.", "Please tell the team."]):
        ledger, c = key_bid(tmp_path / str(n))
        model = ScriptedChat(["Nothing to change.\nAPPLIED"])
        runner = runner_for(ledger, model)
        runner.start(ledger.bid, c["id"], answered(ledger, c, [0], words, f"run_{n}"))
        await runner.wait_idle()
        rec = cr.read(ledger.bid, f"run_{n}")
        assert rec is not None and rec.status == "applied" and len(model.chat_calls) == 1
