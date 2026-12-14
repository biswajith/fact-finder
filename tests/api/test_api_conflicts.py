"""The conflicts routes of a bid: list, answer (by an option or in the customer's own words) and reopen (the answer route's errors: test_api_conflict_answer.py)."""

import pytest
from apikit import bid_with_pdf, client, create_app, make_services, settings_for
from ledger_kit import FACTS, cite, fact

BID = "/api/bids/b1"
Q = f"{BID}/conflicts/q:f_q1"


@pytest.fixture
async def c(app):
    """The client of the shared app."""
    async with client(app) as c:
        yield c


async def test_list(c):
    [q] = (await c.get(f"{BID}/conflicts")).json()
    assert q["id"] == "q:f_q1" and q["status"] == "open" and q["resolution"] is None and len(q["options"]) == 3
    assert (q["origin"], q["kind"], q["title"]) == ("check", "source", "Due date is given twice")
    assert q["fact_ids"] == ["f_q1", "f_d1"]
    assert [(o["label"], o["text"]) for o in q["options"]] == [("Page 1: Schedule", "Bids are due March 3."),
                                                                ("Page 5: Term", "Bids are due March 5."),
                                                                ("Ask the buyer", "")]
    assert [o["question"] for o in q["options"]] == [False, False, True] and all(o["changes"] == [] for o in q["options"])


async def test_answer_with_an_option(c):
    done = (await c.post(f"{Q}/answer", json={"options": [1]})).json()
    assert done["status"] == "resolved" and done["resolution"]["label"] == "Page 5: Term"
    assert done["resolution"]["option"] == 1
    items = (await c.get(f"{BID}/facts")).json()["items"]
    facts = {f["fact_id"]: f for it in items for f in it["facts"]}
    assert facts["f_d1"]["status"] == "valid" and "replaced" in facts["f_d1"]["flags"]  # the date that lost is marked
    assert facts["f_q1"]["resolution"]["text"] == "Bids are due March 5."
    [listed] = (await c.get(f"{BID}/conflicts")).json()
    assert listed["status"] == "resolved" and listed["resolution"]["label"] == "Page 5: Term"
    log = (await c.get(f"{BID}/changes")).json()
    assert [(e["op"], e["source"]) for e in log] == [("resolve", "ui")] and log[0]["conflict_id"] == "q:f_q1"


async def test_answer_with_the_first_option_keeps_the_other_side_out(c):
    done = (await c.post(f"{Q}/answer", json={"options": [0]})).json()
    assert done["resolution"]["label"] == "Page 1: Schedule" and done["resolution"]["option"] == 0
    facts = {f["fact_id"]: f for it in (await c.get(f"{BID}/facts")).json()["items"] for f in it["facts"]}
    assert facts["f_q1"]["resolution"]["text"] == "Bids are due March 3."


async def test_answer_in_your_own_words_and_reopen(c):
    await c.post(f"{Q}/answer", json={"options": [1]})
    reopened = (await c.post(f"{Q}/reopen")).json()
    assert reopened["status"] == "open" and reopened["resolution"] is None
    custom = (await c.post(f"{Q}/answer", json={"text": "March 4"})).json()
    assert custom["resolution"] == {"option": None, "label": "Custom answer", "text": "March 4", "at": custom["resolution"]["at"]}
    assert custom["resolution"]["at"]
    log = (await c.get(f"{BID}/changes")).json()
    assert [(e["op"], e["undone"]) for e in log] == [("resolve", False), ("resolve", True)]  # newest first; reopening undoes the answer given
    assert log[0]["choice"] == "Your own answer: March 4" and log[1]["choice"] == "Page 5: Term"


async def test_reopen_restores_the_facts(c):
    await c.post(f"{Q}/answer", json={"options": [1]})
    await c.post(f"{Q}/reopen")
    facts = {f["fact_id"]: f for it in (await c.get(f"{BID}/facts")).json()["items"] for f in it["facts"]}
    assert facts["f_d1"]["status"] == "conflict" and "replaced" not in facts["f_d1"]["flags"]
    assert facts["f_q1"]["resolution"] is None


async def test_reopen_errors(c):
    assert (await c.post(f"{Q}/reopen")).status_code == 409  # it is not resolved
    assert (await c.post(f"{Q}/reopen")).json() == {"detail": "that conflict is not resolved"}
    assert (await c.post(f"{BID}/conflicts/q:nope/reopen")).json() == {"detail": "no conflict q:nope"}


async def test_the_changes_feed_names_the_conflict_and_its_answer(c):
    await c.post(f"{Q}/answer", json={"options": [1]})
    [entry] = (await c.get(f"{BID}/changes")).json()
    assert entry["conflict_title"] == "Due date is given twice" and entry["choice"] == "Page 5: Term"


async def test_a_resolution_tells_the_card_runner_that_the_bid_changed(c, app, monkeypatch):
    told = []
    monkeypatch.setattr(app.state.services.cards, "notify_change", told.append)
    await c.post(f"{Q}/answer", json={"options": [1]})
    assert [b.bid_id for b in told] == ["b1"]


async def test_the_server_words_each_option_and_the_origin(c):
    [q] = (await c.get(f"{BID}/conflicts")).json()
    assert q["meaning"] == "One document contradicts itself."
    assert {o["effect"] for o in q["options"]} == {
        "Closes the conflict. Both facts stay as they are.", "Changes nothing. The conflict stays open as a question for the buyer."}


async def test_every_conflict_says_who_said_each_of_its_facts(c):
    """A voice for each fact, in the conflict's order, on the list, a resolve and a reopen (the sentences: tests/ledger/test_doc_changes.py)."""
    want = [{"fact_id": "f_q1", "doc_no": 0, "doc_label": "doc", "level": 0, "speaker": "", "side": "", "said": ""},
            {"fact_id": "f_d1", "doc_no": 0, "doc_label": "doc", "level": 0, "speaker": "", "side": "", "said": ""}]
    assert (await c.get(f"{BID}/conflicts")).json()[0]["voices"] == want
    assert (await c.post(f"{Q}/answer", json={"options": [0]})).json()["voices"] == want
    assert (await c.post(f"{Q}/reopen")).json()["voices"] == want


# --- the answer route and the view's new fields (DECISIONS 7.38, 7.39) ---------------------------------------------

async def test_the_view_has_a_question_sources_clashes_and_no_answer_yet(c):
    [q] = (await c.get(f"{BID}/conflicts")).json()
    assert q["question"] == "Which of these is right?" and q["exclusive"] == [2] and q["asked"] is None and q["picks"] == []
    assert [(s["fact_id"], s["doc_label"], s["page"], s["said"]) for s in q["sources"]] == [("f_q1", "doc", "1", ""), ("f_d1", "doc", "1", "")]
    assert all(s["text"] for s in q["sources"]) and q["run"] is None
    assert [(x["a"], x["b"], x["why"]) for x in q["clashes"]] == [(0, 1, "source"), (0, 2, "ask"), (1, 2, "ask")]  # one citation can win; Ask the buyer stands alone
    assert q["clashes"][0]["reason"] == "Only one of these facts can be right."


async def test_answer_with_one_pick_and_the_picks_come_back(c):
    done = (await c.post(f"{Q}/answer", json={"options": [1]})).json()
    assert done["status"] == "resolved" and done["resolution"]["label"] == "Page 5: Term" and done["picks"] == [1]
    assert (await c.get(f"{BID}/conflicts")).json()[0]["picks"] == [1]


async def test_answer_in_own_words_alone_and_with_a_pick(c):
    done = (await c.post(f"{Q}/answer", json={"text": "March 4"})).json()
    assert done["resolution"]["label"] == "Custom answer" and done["picks"] == []
    await c.post(f"{Q}/reopen")
    done = (await c.post(f"{Q}/answer", json={"options": [0], "text": "per the addendum"})).json()
    assert done["picks"] == [0] and "per the addendum" in done["resolution"]["text"]


async def test_answer_that_clashes_is_a_409_with_the_pairs_and_writes_nothing(c):
    r = await c.post(f"{Q}/answer", json={"options": [0, 1]})
    assert r.status_code == 409
    body = r.json()
    assert body["clashes"] == [{"a": 0, "b": 1, "why": "source", "reason": "Only one of these facts can be right."}]
    assert body["detail"].startswith("these answers cannot be given together: Page 1: Schedule and Page 5: Term")
    assert (await c.get(f"{BID}/conflicts")).json()[0]["status"] == "open"
    assert (await c.get(f"{BID}/changes")).json() == []


async def test_the_clash_refusal_body_is_exactly_this(c):
    r = await c.post(f"{Q}/answer", json={"options": [0, 1]})
    assert r.status_code == 409
    assert r.json() == {"detail": "these answers cannot be given together: Page 1: Schedule and Page 5: Term (Only one of these facts can be right.)",
                        "clashes": [{"a": 0, "b": 1, "why": "source", "reason": "Only one of these facts can be right."}]}


async def test_answer_errors(c):
    assert (await c.post(f"{Q}/answer", json={})).json() == {"detail": "choose an option or give a custom answer"}
    assert (await c.post(f"{Q}/answer", json={"options": [], "text": " "})).status_code == 400
    assert (await c.post(f"{Q}/answer", json={"options": [3]})).json() == {"detail": "option must be between 0 and 2"}
    assert (await c.post(f"{Q}/answer", json={"options": [-1]})).status_code == 400
    assert (await c.post(f"{Q}/answer", json={"options": [1, 1]})).json() == {"detail": "an option was given twice"}
    assert (await c.post(f"{Q}/answer", json={"options": ["x"]})).status_code == 400
    assert (await c.post(f"{Q}/answer", json={"options": [0], "zzz": 1})).status_code == 400
    assert (await c.post(f"{BID}/conflicts/q:nope/answer", json={"options": [0]})).json() == {"detail": "no conflict q:nope"}
    assert (await c.get(f"{BID}/changes")).json() == []
    await c.post(f"{Q}/answer", json={"options": [1]})
    assert (await c.post(f"{Q}/answer", json={"options": [0]})).status_code == 409  # already answered: reopen first


# --- the sides of a contradiction -----------------------------------------------------------------------------------

SIDED = {**fact("f_q2", "Q", "The due date is given twice",
                [cite("p1.2", 1, "Bids are due March 3.", "Schedule"), cite("p2.1", 2, "Due by March 3 at noon.", "Schedule"),
                 cite("p5.1", 5, "Bids are due March 5.", "Term")]),
         "sides": [{"text": "Due March 3", "ids": ["p1.2", "p2.1"]}, {"text": "Due March 5", "ids": ["p5.1"]}]}


async def test_a_contradiction_with_sides_has_each_side_with_its_places_and_one_option_for_each(tmp_path, renderer):
    bid_with_pdf(tmp_path, [*[f for f in FACTS if f["category"] != "Q"], SIDED])
    async with client(create_app(settings_for(tmp_path / "runs"), make_services(tmp_path / "runs", renderer=renderer))) as c:
        [q] = (await c.get(f"{BID}/conflicts")).json()
    assert [(o["label"], o["text"], o["citation"], o["question"]) for o in q["options"]] == [
        ("Due March 3", "Due March 3", None, False), ("Due March 5", "Due March 5", None, False), ("Ask the buyer", "", None, True)]
    assert [(s["text"], [(p["unit_id"], p["doc_label"], p["section"], p["page"], p["text"]) for p in s["places"]]) for s in q["sides"]] == [
        ("Due March 3", [("p1.2", "doc", "Schedule", "1", "Bids are due March 3."), ("p2.1", "doc", "Schedule", "2", "Due by March 3 at noon.")]),
        ("Due March 5", [("p5.1", "doc", "Term", "5", "Bids are due March 5.")])]


async def test_a_contradiction_without_sides_has_none(c):
    [q] = (await c.get(f"{BID}/conflicts")).json()
    assert q["sides"] == []
