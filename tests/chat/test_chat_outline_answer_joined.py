"""The answer to an open question of an outline, with the three pieces joined: a real outline made by the outline package, the chat tool
answer_outline, and the API that shows and checks it. Only the model is played (the scripted bot); the matrix view is the made-up bid's."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outline"))

from apikit import client, create_app, make_services, settings_for  # noqa: E402
from chatkit import ScriptedChat, ctx_of, use  # noqa: E402
from outlinekit import bid_view  # noqa: E402
from runkit import bot  # noqa: E402
from test_outline_answer import MERGE, asked_outline, settle  # noqa: E402

from fact_extractor.api.wire import OutlineOut  # noqa: E402
from fact_extractor.domain.records import text  # noqa: E402
from fact_extractor.outline.stored import store_outline, stored_outline, stored_outlines  # noqa: E402
from fact_extractor.summaries import SummaryService  # noqa: E402

BID = "/api/bids/b1"


class MadeUpMatrix:
    """The matrix view of the made-up bid; the outline was made from the same one."""

    def __init__(self, _model) -> None:
        pass

    def view(self, _ledger):
        return bid_view()


@pytest.fixture(autouse=True)
def matrix(monkeypatch):
    monkeypatch.setattr("fact_extractor.chat.tools_outline.MatrixService", MadeUpMatrix)


async def stored_asked(tmp_path):
    """A real outline with one open question, stored in the bid: the ledger, the question and the stored record."""
    ledger, _view, made = await asked_outline(tmp_path)
    stored = store_outline(ledger.bid.paths, {k: v for k, v in made.items() if k != "id"})
    return ledger, stored["questions"][0], stored


def ctx_with_progress(ledger, repair=settle(MERGE)):
    ctx = ctx_of(ledger, SummaryService(bot(repair=repair)))
    said: list[str] = []
    ctx.progress = said.append
    return ctx, said


async def test_an_option_answers_the_question_and_a_second_outline_is_stored(tmp_path):
    ledger, question, old = await stored_asked(tmp_path)
    ctx, said = ctx_with_progress(ledger)
    got = await use(ctx, "answer_outline", finding=text(question, "finding"), option="S3")
    new = got["outline_id"]
    assert new != old["id"] and stored_outlines(ledger.bid.paths) == {old["id"], new} and got["marker"] == f"[[outline:{new}]]"
    kept = stored_outline(ledger.bid.paths, new)
    assert text(kept, "answered_from") == old["id"] and text(question, "finding") not in [q["finding"] for q in kept["questions"]]
    assert got["questions"] == [] and got["answered"]["question"] == question["question"] and got["answered"]["answer"] == "Form P Price form"
    assert got["answered"]["did"] and all(got["answered"]["did"])
    assert said and "Applying your answer" in said[0]


async def test_the_customers_own_words_answer_it_too(tmp_path):
    ledger, question, old = await stored_asked(tmp_path)
    ctx, said = ctx_with_progress(ledger)
    got = await use(ctx, "answer_outline", finding=text(question, "finding"), words="the form is the price part")
    new = got["outline_id"]
    assert new != old["id"] and stored_outlines(ledger.bid.paths) == {old["id"], new} and got["marker"] == f"[[outline:{new}]]"
    kept = stored_outline(ledger.bid.paths, new)
    assert text(kept, "answered_from") == old["id"] and kept["questions"] == []
    assert got["answered"]["question"] == question["question"] and got["answered"]["answer"] == "the form is the price part"
    assert got["answered"]["did"] and said


async def test_the_page_can_answer_the_outline_until_it_is_answered_and_then_shows_the_answer(tmp_path):
    ledger, question, old = await stored_asked(tmp_path)
    root = tmp_path / "runs"
    async with client(create_app(settings_for(root), make_services(root))) as c:
        async def view(oid):
            return OutlineOut.model_validate((await c.get(f"{BID}/chat/outlines/{oid}")).json())

        before = await view(old["id"])
        assert before.answerable is True and [q.finding for q in before.questions] == [text(question, "finding")]
        assert [o.key for o in before.questions[0].options] == ["S2", "S3"] and all(o.label for o in before.questions[0].options)
        ctx, _said = ctx_with_progress(ledger)
        new = (await use(ctx, "answer_outline", finding=text(question, "finding"), option="S3"))["outline_id"]
        assert (await view(old["id"])).answerable is False
        after = await view(new)
        assert after.answerable is True and after.questions == []
        assert [(a.question, a.answer) for a in after.answers] == [(question["question"], "Form P Price form")]


async def test_a_click_on_the_real_outlines_question_is_checked_before_the_chat_streams(tmp_path):
    ledger, question, old = await stored_asked(tmp_path)
    root = tmp_path / "runs"
    finding = text(question, "finding")
    app = create_app(settings_for(root, compose_effort=None), make_services(root, chat=ScriptedChat(["Thanks."])))
    async with client(app) as c:
        wrong = await c.post(f"{BID}/chat", json={"message": "x", "outline_choice": {"outline_id": old["id"], "finding": finding, "option": "S1"}})
        assert wrong.status_code == 400 and "S2" in wrong.json()["detail"] and "S3" in wrong.json()["detail"]
        assert (await c.get(f"{BID}/chat")).json() == []
        good = await c.post(f"{BID}/chat", json={"message": "Price", "outline_choice": {"outline_id": old["id"], "finding": finding, "option": "S3"}})
        assert good.status_code == 200, good.text
