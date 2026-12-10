"""The chat's edit_outline tool: the customer changes the bid's latest outline in their own words, or withdraws one of their
instructions; and the outline made again passes the latest outline's instructions on. The tool's own checks and results are tested
with the outline package's edit played by a stand-in; then whole chat turns run the real outline package (the richer bid of the
outline tests) under a scripted model. No real model is called."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outline"))

from chatkit import ScriptedChat, call, ctx_of, run_chat, use  # noqa: E402
from outlinekit import make_rich_bid, rich_view  # noqa: E402
from runkit import carrying_out, made_again, plain_bot, plain_outline  # noqa: E402

from fact_extractor.chat import planprompts as PP  # noqa: E402
from fact_extractor.chat.tools import BY_NAME, READ_TOOLS, run_tool  # noqa: E402
from fact_extractor.chat.tools_outline import NOTHING_CHANGED  # noqa: E402
from fact_extractor.domain.records import text  # noqa: E402
from fact_extractor.llm import ToolCall  # noqa: E402
from fact_extractor.outline import Edited, OutlineError, Watch  # noqa: E402
from fact_extractor.outline.stored import latest_outline, store_outline, stored_outline, stored_outlines  # noqa: E402
from fact_extractor.chat.holder import ModelHolder  # noqa: E402
from test_chat_plan import listed  # noqa: E402

WORDS = "answer R3 in the price form"
MOVE = [[{"tool": "move_items", "labels": ["R3"], "from": "S1", "to": "S3"}], [{"tool": "done"}]]
GUIDE = "in the management part, lead with the monthly report"
ALONE = "call edit_outline alone, in its own reply: it takes several minutes, so no other tool may be called in the same reply"
ONE_OF = ("words and withdraw: send exactly one of them, words (the customer's instruction) or withdraw (the ID of one of their "
          "instructions)")


class MadeUpMatrix:
    """The matrix view of the richer bid; the outline was made from the same one."""

    def __init__(self, _model) -> None:
        pass

    def view(self, _ledger):
        return rich_view()


@pytest.fixture(autouse=True)
def matrix(monkeypatch):
    monkeypatch.setattr("fact_extractor.chat.tools_outline.MatrixService", MadeUpMatrix)


def instruction(iid: str = "I1", words: str = WORDS, **kw) -> dict:
    return {"id": iid, "source": "words", "words": words, "at": "2026-12-07T10:00:00+00:00", "state": "applied", "reason": "",
            "did": ["Moved 1 item(s) (R3) from S1 to S3"], "guidance": [], "withdrawn_at": "", **kw}


class Editing:
    """Stands in for the outline package's edit_outline and withdraw_instruction: what each was given, and the outline it gives
    (`changed` False: nothing changed)."""

    def __init__(self) -> None:
        self.seen: list[dict] = []
        self.changed = True
        self.fail: str | None = None

    def _given(self, record, **kw) -> None:
        self.seen.append({"id": record["id"], **kw})
        if self.fail:
            raise OutlineError(self.fail)

    async def edit_outline(self, _client, _ledger, _view, *, record, words, watch=Watch(), closed=None) -> Edited:
        self._given(record, words=words)
        if watch.progress:
            watch.progress("Changing the outline (turn 1 of 6)")
        edited = {"instruction": "I1", "words": words, "state": "applied" if self.changed else "not applied", "did": ["Moved R3"] if self.changed else [],
                  "refused": [], "why_not": "" if self.changed else "no tool can split a part", "also_changed": [], "changed": self.changed}
        if not self.changed:
            return Edited(None, edited)
        new = {k: v for k, v in record.items() if k != "id"}
        return Edited({**new, "answered_from": record["id"], "instructions": [instruction(words=words)]}, edited)

    async def withdraw_instruction(self, _client, _ledger, _view, *, record, instruction, watch=Watch(), closed=None) -> Edited:
        self._given(record, withdraw=instruction)
        given = [{**i, "state": "withdrawn", "withdrawn_at": "2026-12-07T11:00:00+00:00"} if i["id"] == instruction else i for i in record["instructions"]]
        new = {**{k: v for k, v in record.items() if k != "id"}, "answered_from": record["id"], "instructions": given}
        return Edited(new, {"withdrawn": instruction, "words": WORDS, "stays": ["Moved 1 item(s) (R3) from S1 to S3"]})


@pytest.fixture
def editing(monkeypatch):
    e = Editing()
    monkeypatch.setattr("fact_extractor.chat.tools_outline.edit_outline", e.edit_outline)
    monkeypatch.setattr("fact_extractor.chat.tools_outline.withdraw_instruction", e.withdraw_instruction)
    return e


async def stored_plain(tmp_path, *, instructions=None):
    """The richer bid's outline with no question, stored in the bid (with `instructions` when given): (ledger, stored record)."""
    ledger, _view, made = await plain_outline(tmp_path)
    body = {k: v for k, v in made.items() if k != "id"}
    if instructions is not None:
        body["instructions"] = instructions
    return ledger, store_outline(ledger.bid.paths, body)


def chat_ctx(ledger, model=None):
    ctx = ctx_of(ledger, ModelHolder(model or plain_bot()))
    said: list[str] = []
    ctx.progress = said.append
    return ctx, said


# ---- the tool's own checks and results (the outline package's edit played by a stand-in)
async def test_a_change_stores_the_new_outline_and_tells_its_summary_what_was_done_and_the_instructions(tmp_path, editing):
    ledger, old = await stored_plain(tmp_path)
    ctx, said = chat_ctx(ledger)
    got = await use(ctx, "edit_outline", words=WORDS)
    new = got["outline_id"]
    assert new != old["id"] and stored_outlines(ledger.bid.paths) == {old["id"], new} and got["marker"] == f"[[outline:{new}]]"
    assert editing.seen == [{"id": old["id"], "words": WORDS}] and said == ["Changing the outline (turn 1 of 6)"]
    assert got["edited"] == {"instruction": "I1", "words": WORDS, "state": "applied", "did": ["Moved R3"], "refused": [], "why_not": "",
                             "also_changed": [], "changed": True}
    assert "changed" not in got and "said" not in got
    assert got["instructions"] == [{"id": "I1", "words": WORDS, "source": "words", "state": "applied", "reason": "", "guidance": []}]
    assert text(stored_outline(ledger.bid.paths, new), "answered_from") == old["id"] and BY_NAME["edit_outline"].changes == ("outlines",)


async def test_a_change_that_changes_nothing_stores_nothing_and_says_so(tmp_path, editing):
    ledger, old = await stored_plain(tmp_path)
    editing.changed = False
    got = await use(chat_ctx(ledger)[0], "edit_outline", words="split the technical part in two")
    assert stored_outlines(ledger.bid.paths) == {old["id"]} and got["outline_id"] == old["id"] and got["marker"] == f"[[outline:{old['id']}]]"
    assert (got["changed"], got["said"]) == (False, "Nothing in the outline was changed, so no new outline was stored.") and got["said"] == NOTHING_CHANGED
    assert got["edited"]["why_not"] == "no tool can split a part" and got["edited"]["state"] == "not applied" and got["instructions"] == []


async def test_a_withdrawal_stores_the_outline_and_says_what_stays(tmp_path, editing):
    ledger, old = await stored_plain(tmp_path, instructions=[instruction()])
    ctx, _ = chat_ctx(ledger)
    result = await run_tool(ctx, ToolCall("c1", "edit_outline", json.dumps({"withdraw": "I1"})))
    got = result.result
    assert result.event == {"type": "tool", "name": "edit_outline", "label": "Withdrew instruction I1", "ok": True}
    assert editing.seen == [{"id": old["id"], "withdraw": "I1"}] and len(stored_outlines(ledger.bid.paths)) == 2
    assert got["edited"] == {"withdrawn": "I1", "words": WORDS, "stays": ["Moved 1 item(s) (R3) from S1 to S3"]}
    assert got["said"] == ("Instruction I1 is withdrawn: it will not be applied when the outline is made again. What it changed stays in "
                           "this outline until the outline is made again or you say how it should be instead.")
    assert [(i["id"], i["state"]) for i in got["instructions"]] == [("I1", "withdrawn")]


async def test_a_change_in_words_is_labelled_as_a_change(tmp_path, editing):
    ledger, _ = await stored_plain(tmp_path)
    result = await run_tool(chat_ctx(ledger)[0], ToolCall("c1", "edit_outline", json.dumps({"words": WORDS})))
    assert result.event["label"] == "Changed the outline" and result.changed is True


async def test_it_refuses_to_run_with_another_tool_in_the_same_reply(tmp_path, editing):
    ledger, _ = await stored_plain(tmp_path)
    ctx, _ = chat_ctx(ledger)
    ctx.other_calls = 2
    result = await run_tool(ctx, ToolCall("c1", "edit_outline", json.dumps({"words": WORDS})))
    assert result.result == {"error": ALONE} and editing.seen == [] and len(stored_outlines(ledger.bid.paths)) == 1


@pytest.mark.parametrize("args", [{}, {"words": WORDS, "withdraw": "I1"}])
async def test_exactly_one_of_words_and_withdraw_is_taken(tmp_path, editing, args):
    ledger, _ = await stored_plain(tmp_path, instructions=[instruction()])
    result = await run_tool(chat_ctx(ledger)[0], ToolCall("c1", "edit_outline", json.dumps(args)))
    assert result.result == {"error": ONE_OF} and editing.seen == []


async def test_withdrawing_an_instruction_the_outline_does_not_have_names_those_it_has(tmp_path, editing):
    ledger, old = await stored_plain(tmp_path, instructions=[instruction(), instruction("I2", GUIDE, state="withdrawn", withdrawn_at="2026-12-07T11:00:00+00:00")])
    ctx, _ = chat_ctx(ledger)
    result = await run_tool(ctx, ToolCall("c1", "edit_outline", json.dumps({"withdraw": "I3"})))
    assert result.result == {"error": f"withdraw: 'I3' is not one of the customer's instructions in outline {old['id']}; they are: "
                                      f'I1 ("{WORDS}"), I2 ("{GUIDE}")'}
    result = await run_tool(ctx, ToolCall("c2", "edit_outline", json.dumps({"withdraw": "I2"})))
    assert result.result == {"error": "instruction I2 was already withdrawn on 2026-12-07"} and editing.seen == []


@pytest.mark.parametrize(("args", "why"), [
    ({"words": ""}, "words: String should have at least 1 character"),
    ({"words": "x" * 501}, "words: String should have at most 500 characters"),
    ({"withdraw": "3"}, "withdraw: String should match pattern '^I[1-9][0-9]*$'"),
    ({"withdraw": "I0"}, "withdraw: String should match pattern"),
    ({"words": WORDS, "outline_id": "../x"}, "outline_id: String should match pattern"),
    ({"instruction": WORDS}, "unknown argument instruction; the arguments are: words, withdraw, outline_id"),
])
async def test_bad_arguments_are_refused_and_say_what_to_send(tmp_path, editing, args, why):
    ledger, _ = await stored_plain(tmp_path)
    result = await run_tool(chat_ctx(ledger)[0], ToolCall("c1", "edit_outline", json.dumps(args)))
    assert result.event["ok"] is False and why in result.result["error"] and editing.seen == []


async def test_no_outline_says_to_make_one_and_a_replaced_one_names_the_one_to_change(tmp_path, editing):
    ledger, _ = make_rich_bid(tmp_path)
    ctx, _ = chat_ctx(ledger)
    result = await run_tool(ctx, ToolCall("c1", "edit_outline", json.dumps({"words": WORDS})))
    assert result.result == {"error": "no outline has been made for this bid: call outline to make one"}
    ledger, old = await stored_plain(tmp_path / "b")
    new = store_outline(ledger.bid.paths, {**{k: v for k, v in old.items() if k != "id"}, "created": "2099-01-01T00:00:00+00:00"})
    result = await run_tool(chat_ctx(ledger)[0], ToolCall("c1", "edit_outline", json.dumps({"words": WORDS, "outline_id": old["id"]})))
    assert result.result == {"error": f"outline {old['id']} was replaced by {new['id']}: change that one"} and editing.seen == []


async def test_what_the_outline_package_refuses_is_passed_through_and_nothing_is_stored(tmp_path, editing):
    ledger, _ = await stored_plain(tmp_path)
    editing.fail = "the instruction could not be carried out: finding I1 is open after the turns; no call settled it; nothing was changed"
    result = await run_tool(chat_ctx(ledger)[0], ToolCall("c1", "edit_outline", json.dumps({"words": "move it"})))
    assert result.result == {"error": editing.fail} and len(stored_outlines(ledger.bid.paths)) == 1


async def test_while_exploring_the_edit_is_refused_so_it_is_a_step_of_the_plan(tmp_path, editing):
    ledger, _ = await stored_plain(tmp_path)
    ctx, _ = chat_ctx(ledger)
    ctx.exploring = True
    assert "edit_outline" not in READ_TOOLS
    result = await run_tool(ctx, ToolCall("c1", "edit_outline", json.dumps({"words": WORDS})))
    assert result.result == {"error": PP.EXPLORE_REFUSED} and editing.seen == [] and len(stored_outlines(ledger.bid.paths)) == 1


async def test_get_outline_tells_the_instructions_and_a_part_the_instructions_it_follows(tmp_path):
    ledger, _view, made = await plain_outline(tmp_path)
    body = {k: v for k, v in made.items() if k != "id"}
    body["parts"] = [{**p, "guidance": ["I2"] if p["key"] == "S2" else []} for p in body["parts"]]
    body["instructions"] = [instruction(), instruction("I2", GUIDE, guidance=["S2"], did=[])]
    store_outline(ledger.bid.paths, body)
    ctx, _ = chat_ctx(ledger)
    told = await use(ctx, "get_outline")
    assert told["instructions"] == [{"id": "I1", "words": WORDS, "source": "words", "state": "applied", "reason": "", "guidance": []},
                                    {"id": "I2", "words": GUIDE, "source": "words", "state": "applied", "reason": "", "guidance": ["S2"]}]
    assert (await use(ctx, "get_outline", part="S2"))["guidance"] == [{"id": "I2", "words": GUIDE}]
    assert (await use(ctx, "get_outline", part="S1"))["guidance"] == []


class Making:
    """Stands in for the outline package's make_outline: the instructions it was given."""

    def __init__(self, record: dict) -> None:
        self.record = record
        self.given: list[list[dict]] = []

    async def make_outline(self, _client, _ledger, _view, *, about, watch=Watch(), instructions=()):
        self.given.append(list(instructions))
        return {k: v for k, v in self.record.items() if k != "id"}


async def test_making_the_outline_again_passes_the_latest_outlines_instructions_on(tmp_path, monkeypatch):
    ledger, _view, made = await plain_outline(tmp_path)
    making = Making(made)
    monkeypatch.setattr("fact_extractor.chat.tools_outline.make_outline", making.make_outline)
    ctx, _ = chat_ctx(ledger)
    await use(ctx, "outline")
    assert making.given == [[]]  # no outline yet
    given = [instruction(), instruction("I2", GUIDE, state="withdrawn", withdrawn_at="2026-12-07T11:00:00+00:00")]
    store_outline(ledger.bid.paths, {**{k: v for k, v in made.items() if k != "id"}, "created": "2099-01-01T00:00:00+00:00", "instructions": given})
    await use(ctx, "outline", new=True)
    assert making.given[1] == given  # every one, the withdrawn one too: the history is kept


async def test_an_edit_no_tool_refused_tells_the_model_so_and_lists_the_tools_it_did_not_try(tmp_path, monkeypatch):
    ledger, _old = await stored_plain(tmp_path)

    async def stub(_client, _ledger, _view, *, record, words, watch=None, closed=None):
        return Edited(None, {"instruction": "I1", "words": words, "state": "not applied", "did": [], "refused": [], "why_not": "no tool can do it",
                             "also_changed": [], "changed": False, "unbacked": True, "untried": ["merge_parts", "move_part"]})

    monkeypatch.setattr("fact_extractor.chat.tools_outline.edit_outline", stub)
    ctx, _ = chat_ctx(ledger)
    got = await use(ctx, "edit_outline", words=WORDS)
    assert got["changed"] is False and got["said"].startswith("Nothing in the outline was changed, so no new outline was stored. No tool refused it: ")
    assert "do not tell the customer it cannot be done" in got["said"] and "did not try for this instruction: merge_parts, move_part." in got["said"]
    assert got["edited"]["unbacked"] is True


# ---- whole turns: the real outline package under a scripted model
def tool_result(model: ScriptedChat, call_id: str) -> dict:
    """What the chat model was told a call returned."""
    return json.loads(next(m["content"] for m in model.seen[-1] if m["role"] == "tool" and m["tool_call_id"] == call_id))


async def test_a_change_in_words_is_looked_up_planned_carried_out_and_told(tmp_path):
    ledger, old = await stored_plain(tmp_path)
    svc = ModelHolder(plain_bot(repair=carrying_out(MOVE)))
    chat = ScriptedChat([call("get_outline", "x1")],
                        [call("propose_plan", "p1", steps=["Change the outline: answer R3 in the price form (S3)", "Answer"], changes=[],
                              findings="R3 is answered in full in S1 3 Technical; S3 is Form P Price form.")],
                        [call("edit_outline", "e1", words=WORDS)],
                        ["R3 is now answered in the price form."])
    events = await run_chat(ledger, svc, chat, "answer R3 in the price form", listed("risky"))
    tools = [(e["name"], e["ok"]) for e in events if e["type"] == "tool"]
    assert tools == [("get_outline", True), ("propose_plan", True), ("edit_outline", True)]
    progress = [e["text"] for e in events if e["type"] == "progress" and e["name"] == "edit_outline"]
    assert progress[:5] + progress[-1:] == ["Changing the outline (turn 1 of 6)",
                                            'Moved 1 item(s) (R3) from 3 Technical to Form P Price form (the customer\'s words: "answer R3 in the price form")',
                                            "Changing the outline (turn 2 of 6)", "Carried out the customer's instruction I1: the customer said so",
                                            "Writing the parts that changed", "Putting the outline together"]
    assert sorted(line.split(" (")[0] for line in progress[5:-1]) == ["Written: 3 Technical", "Written: Form P Price form"]
    new = latest_outline(ledger.bid.paths)
    assert new is not None and new["id"] != old["id"] and new["answered_from"] == old["id"]
    assert [(p["key"], p["items"]) for p in new["parts"]] == [("S1", ["R1", "R4", "R6", "R7", "G1", "G2", "G3"]), ("S2", []), ("S3", ["R3"])]
    told = tool_result(chat, "e1")
    assert told["outline_id"] == new["id"] and told["marker"] == f"[[outline:{new['id']}]]"
    assert told["edited"] == {"instruction": "I1", "words": WORDS, "state": "applied", "did": new["instructions"][0]["did"], "refused": [],
                              "why_not": "", "also_changed": [], "changed": True}
    assert told["edited"]["did"][0].startswith("Moved 1 item(s) (R3) from S1 (3 Technical) to S3 (Form P Price form)")
    assert told["instructions"] == [{"id": "I1", "words": WORDS, "source": "words", "state": "applied", "reason": "", "guidance": []}]
    assert events[-1]["message"]["text"].endswith("R3 is now answered in the price form.")


async def test_a_stale_outline_is_refused_with_what_to_do(tmp_path):
    ledger, old = await stored_plain(tmp_path)
    ledger.delete("f_r2")
    ctx, said = chat_ctx(ledger)
    result = await run_tool(ctx, ToolCall("c1", "edit_outline", json.dumps({"words": WORDS})))
    assert result.result == {"error": f"the bid changed since outline {old['id']} was made: make the outline again (the customer's instructions "
                                      "are applied again), then change it"}
    assert said == [] and len(stored_outlines(ledger.bid.paths)) == 1


GONE = "R9 is no longer one of the bid's items"


def again(user: str, n: int) -> dict:
    """The repair agent of the outline made again: I1 applied again under the new keys, I2 left with the reason."""
    if "\nI1 | I |" in user:
        return {"calls": [{"tool": "move_items", "finding": "I1", "reason": "as before", "labels": ["R3"], "from": "S2", "to": "S1"},
                          {"tool": "done", "finding": "I1", "reason": "R3 is in the price form again"}]}
    return {"calls": [{"tool": "no_change", "finding": "I2", "reason": GONE}]}


async def test_making_the_outline_again_applies_the_instructions_again_and_says_which_were_not(tmp_path):
    ledger, _ = await stored_plain(tmp_path)
    ctx, _ = chat_ctx(ledger, plain_bot(repair=carrying_out(MOVE)))
    first = await use(ctx, "edit_outline", words=WORDS)
    edited = stored_outline(ledger.bid.paths, first["outline_id"])
    gone = instruction("I2", "mention R9 in the technical part", did=["Also mentioned 1 item(s) (R9) at S1 (3 Technical)"])
    store_outline(ledger.bid.paths, {**{k: v for k, v in edited.items() if k != "id"}, "created": "2099-01-01T00:00:00+00:00",
                                     "instructions": [*edited["instructions"], gone]})
    chat = ScriptedChat([call("outline", "o1", new=True)], ["Made again: I1 still holds; I2 was not applied."])
    events = await run_chat(ledger, ModelHolder(made_again(repair=again)), chat, "make the outline again")
    assert [(e["name"], e["ok"]) for e in events if e["type"] == "tool"] == [("outline", True)]
    told = tool_result(chat, "o1")
    assert told["instructions"] == [
        {"id": "I1", "words": WORDS, "source": "words", "state": "applied", "reason": "", "guidance": []},
        {"id": "I2", "words": "mention R9 in the technical part", "source": "words", "state": "not applied", "reason": GONE, "guidance": []}]
    remade = stored_outline(ledger.bid.paths, told["outline_id"])
    assert [(p["key"], p["title"], p["items"]) for p in remade["parts"]][0] == ("S1", "Form P Price form", ["R3"])
    assert "answered_from" not in remade or not remade["answered_from"]
