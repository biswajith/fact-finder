"""A click on an open question of an outline: what the chat POST checks before it streams, what the turn is told, and what the page
is shown about an outline's answers. No model is called; the outline package's checks are played by a stand-in."""

import pytest
from apikit import client, create_app, make_services, settings_for
from apikit_facts import events_of
from chatkit import ScriptedChat

from fact_extractor.api.wire import OutlineOut
from fact_extractor.bid.manifest import Bid
from fact_extractor.chat import ChatStore
from fact_extractor.outline import OutlineError
from fact_extractor.outline.stored import store_outline
from fact_extractor.store import Layout

BID = "/api/bids/b1"
ZERO = {"total": 0, "in_parts": 0, "group": 0, "whole": 0, "left_out": 0, "no_response": 0, "sending": 0, "not_criteria": 0, "not_placed": 0}
QUESTION = {"question": "Where does the price form go?", "kind": "part", "finding": "F1", "reason": "r",
            "options": [{"key": "S1", "label": "Technical"}, {"key": "S2", "label": "Price"}]}
RECORD = {"about": "Bid A", "created": "2026-12-06T10:00:00+00:00", "built_from": "x", "model": "m", "parts": [], "groups": [], "items": [],
          "totals": {"requirement": ZERO}, "questions": [QUESTION], "repair": None, "faults": [], "calls": {}, "markdown": "# Outline\n"}


def answerable(rec) -> str:
    return "" if rec["questions"] else "the outline has no open question"


def check_answer(rec, *, finding, option, words):
    question = next((q for q in rec["questions"] if q["finding"] == finding), None)
    if question is None:
        raise OutlineError(f"no open question with finding {finding}; the open ones are: {', '.join(q['finding'] for q in rec['questions'])}")
    if option not in [o["key"] for o in question["options"]]:
        raise OutlineError(f"{option} is not an option of the question {finding}; the options are: S1, S2")
    return question


@pytest.fixture(autouse=True)
def checks(monkeypatch):
    for module in ("fact_extractor.chat.tools_outline", "fact_extractor.api.chat"):
        monkeypatch.setattr(f"{module}.answerable", answerable)
    monkeypatch.setattr("fact_extractor.chat.tools_outline.check_answer", check_answer)


def stored(root, **changes):
    return store_outline(Bid(Layout(root), "b1").paths, {**RECORD, **changes})["id"]


def click(oid, finding="F1", option="S2"):
    return {"message": "Price", "outline_choice": {"outline_id": oid, "finding": finding, "option": option}}


async def test_a_good_click_reaches_the_turn_is_logged_and_the_model_is_told_which_button(root):
    oid = stored(root)
    model = ScriptedChat(["Thanks."])
    app = create_app(settings_for(root, compose_effort=None), make_services(root, chat=model))
    async with client(app) as c:
        r = await c.post(f"{BID}/chat", json=click(oid))
        assert r.status_code == 200, r.text
        assert events_of(r.text)[-1]["message"]["text"] == "Thanks."
    note = model.seen[0][-1]
    assert note["role"] == "system" and note["content"].startswith("The customer picked: Price (S2)\n")
    assert f"outline {oid}" in note["content"] and "Where does the price form go?" in note["content"]
    assert f"Call answer_outline alone, with outline_id {oid}, finding F1 and option S2" in note["content"]
    assert model.seen[0][-2] == {"role": "user", "content": "Price"}
    store = ChatStore(Bid(Layout(root), "b1"))
    logged = [e for e in store.events(store.sessions()[0]["session_id"]) if e["event"] == "outline_choice"]
    assert [(e["outline_id"], e["finding"], e["option"]) for e in logged] == [(oid, "F1", "S2")]


async def test_a_click_that_is_not_allowed_is_400_with_why_and_nothing_is_said(root):
    old = stored(root)
    new = stored(root, created="2026-12-06T11:00:00+00:00")
    closed = stored(root, created="2026-12-06T12:00:00+00:00", questions=[])
    model = ScriptedChat(["x"])
    app = create_app(settings_for(root, compose_effort=None), make_services(root, chat=model))
    async with client(app) as c:
        async def refused(body):
            r = await c.post(f"{BID}/chat", json=body)
            assert r.status_code == 400
            return r.json()["detail"]

        assert await refused(click("o_0123456789")) == "no outline o_0123456789 for this bid"
        assert await refused(click(old)) == f"outline {old} was replaced by {closed}: answer its question there"
        assert await refused(click(new)) == f"outline {new} was replaced by {closed}: answer its question there"
        assert await refused(click(closed)) == "the outline has no open question"
        assert (await c.get(f"{BID}/chat")).json() == [] and model.chat_calls == []


async def test_a_click_on_an_unknown_question_or_option_is_400_with_the_outline_packages_words(root):
    oid = stored(root)
    app = create_app(settings_for(root, compose_effort=None), make_services(root, chat=ScriptedChat(["x"])))
    async with client(app) as c:
        r = await c.post(f"{BID}/chat", json=click(oid, finding="F9"))
        assert r.status_code == 400 and r.json()["detail"] == "no open question with finding F9; the open ones are: F1"
        r = await c.post(f"{BID}/chat", json=click(oid, option="S9"))
        assert r.status_code == 400 and r.json()["detail"] == "S9 is not an option of the question F1; the options are: S1, S2"
        r = await c.post(f"{BID}/chat", json={"message": "x", "outline_choice": {"outline_id": oid, "finding": "F1"}})
        assert r.status_code == 400  # option is required
        assert (await c.get(f"{BID}/chat")).json() == []


async def test_both_kinds_of_click_together_are_400(root):
    oid = stored(root)
    app = create_app(settings_for(root, compose_effort=None), make_services(root, chat=ScriptedChat(["x"])))
    async with client(app) as c:
        body = {**click(oid), "choice": {"ask_id": "a_1", "option": "f_d1"}}
        r = await c.post(f"{BID}/chat", json=body)
        assert r.status_code == 400 and r.json()["detail"] == "send choice or outline_choice, not both"
        assert (await c.get(f"{BID}/chat")).json() == []


async def test_the_outline_shows_its_questions_with_keys_its_answers_and_whether_it_can_be_answered(root):
    old = stored(root)
    answers = [{"finding": "F0", "question": "Which volume?", "option": "S1", "answer": "Technical", "state": "applied", "did": ["x"]}]
    new = stored(root, created="2026-12-06T11:00:00+00:00", answers=answers, answered_from=old)
    done = stored(root, created="2026-12-06T09:00:00+00:00", questions=[])
    app = create_app(settings_for(root), make_services(root))
    async with client(app) as c:
        async def view(oid):
            return OutlineOut.model_validate((await c.get(f"{BID}/chat/outlines/{oid}")).json())

        latest = await view(new)
        assert latest.answerable is True and [(a.question, a.answer) for a in latest.answers] == [("Which volume?", "Technical")]
        assert [(q.finding, q.question, [(o.key, o.label) for o in q.options]) for q in latest.questions] == [
            ("F1", "Where does the price form go?", [("S1", "Technical"), ("S2", "Price")])]
        replaced = await view(old)
        assert replaced.answerable is False and replaced.answers == [] and replaced.questions[0].finding == "F1"
        assert (await view(done)).answerable is False
