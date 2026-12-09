"""The conflicts routes of a bid: list, resolve (by an option or in the customer's own words), errors, and reopen."""

import pytest
from apikit import client

BID = "/api/bids/b1"
Q = f"{BID}/conflicts/q:f_q1"


@pytest.fixture
async def c(app):
    """The client of the shared app; a write starts the summaries' rebuild in the background: let it end with the test."""
    async with client(app) as c:
        yield c
    await app.state.services.summaries.wait_idle()


async def test_list(c):
    [q] = (await c.get(f"{BID}/conflicts")).json()
    assert q["id"] == "q:f_q1" and q["status"] == "open" and q["resolution"] is None and len(q["options"]) == 2
    assert (q["origin"], q["kind"], q["title"]) == ("check", "source", "Due date is given twice")
    assert q["fact_ids"] == ["f_q1", "f_d1"]
    assert [(o["label"], o["text"]) for o in q["options"]] == [("Page 1: Schedule", "Bids are due March 3."),
                                                                ("Page 5: Term", "Bids are due March 5.")]
    assert all(o["question"] is False and o["changes"] == [] for o in q["options"])


async def test_resolve_with_an_option(c):
    done = (await c.post(f"{Q}/resolve", json={"option": 1})).json()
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


async def test_resolve_with_the_first_option_keeps_the_other_side_out(c):
    done = (await c.post(f"{Q}/resolve", json={"option": 0})).json()
    assert done["resolution"]["label"] == "Page 1: Schedule" and done["resolution"]["option"] == 0
    facts = {f["fact_id"]: f for it in (await c.get(f"{BID}/facts")).json()["items"] for f in it["facts"]}
    assert facts["f_q1"]["resolution"]["text"] == "Bids are due March 3."


async def test_resolve_in_your_own_words_and_reopen(c):
    await c.post(f"{Q}/resolve", json={"option": 1})
    reopened = (await c.post(f"{Q}/reopen")).json()
    assert reopened["status"] == "open" and reopened["resolution"] is None
    custom = (await c.post(f"{Q}/resolve", json={"text": "March 4"})).json()
    assert custom["resolution"] == {"option": None, "label": "Custom answer", "text": "March 4", "at": custom["resolution"]["at"]}
    assert custom["resolution"]["at"]
    log = (await c.get(f"{BID}/changes")).json()
    assert [(e["op"], e["undone"]) for e in log] == [("resolve", False), ("resolve", True)]  # newest first; reopening undoes the answer given
    assert log[0]["choice"] == "Your own answer: March 4" and log[1]["choice"] == "Page 5: Term"


async def test_reopen_restores_the_facts(c):
    await c.post(f"{Q}/resolve", json={"option": 1})
    await c.post(f"{Q}/reopen")
    facts = {f["fact_id"]: f for it in (await c.get(f"{BID}/facts")).json()["items"] for f in it["facts"]}
    assert facts["f_d1"]["status"] == "conflict" and "replaced" not in facts["f_d1"]["flags"]
    assert facts["f_q1"]["resolution"] is None


async def test_resolve_errors(c):
    assert (await c.post(f"{Q}/resolve", json={"option": 5})).json() == {"detail": "option must be between 0 and 1"}
    assert (await c.post(f"{Q}/resolve", json={"option": -1})).status_code == 400
    assert (await c.post(f"{Q}/resolve", json={})).json() == {"detail": "choose an option or give a custom answer"}
    assert (await c.post(f"{Q}/resolve", json={"text": "  "})).status_code == 400
    assert (await c.post(f"{Q}/resolve", json={"option": "first"})).status_code == 400
    assert (await c.post(f"{Q}/resolve", json={"option": 0, "zzz": 1})).status_code == 400  # a field it does not know
    assert (await c.post(f"{Q}/resolve", content=b"nope", headers={"content-type": "application/json"})).status_code == 400
    assert (await c.post(f"{Q}/resolve")).status_code == 400  # no body
    assert (await c.post(f"{BID}/conflicts/q:nope/resolve", json={"option": 0})).json() == {"detail": "no conflict q:nope"}
    assert (await c.get(f"{BID}/conflicts")).json()[0]["status"] == "open"  # nothing was changed
    assert (await c.get(f"{BID}/changes")).json() == []


async def test_resolve_twice_is_a_conflict_until_it_is_reopened(c):
    await c.post(f"{Q}/resolve", json={"option": 1})
    r = await c.post(f"{Q}/resolve", json={"option": 0})
    assert r.status_code == 409 and "reopen" in r.json()["detail"]
    assert (await c.post(f"{Q}/resolve", json={"text": "x"})).status_code == 409
    assert (await c.get(f"{BID}/conflicts")).json()[0]["resolution"]["label"] == "Page 5: Term"  # the first answer stands
    await c.post(f"{Q}/reopen")
    assert (await c.post(f"{Q}/resolve", json={"option": 0})).status_code == 200


async def test_reopen_errors(c):
    assert (await c.post(f"{Q}/reopen")).status_code == 409  # it is not resolved
    assert (await c.post(f"{Q}/reopen")).json() == {"detail": "that conflict is not resolved"}
    assert (await c.post(f"{BID}/conflicts/q:nope/reopen")).json() == {"detail": "no conflict q:nope"}


async def test_the_changes_feed_names_the_conflict_and_its_answer(c):
    await c.post(f"{Q}/resolve", json={"option": 1})
    [entry] = (await c.get(f"{BID}/changes")).json()
    assert entry["conflict_title"] == "Due date is given twice" and entry["choice"] == "Page 5: Term"


async def test_a_resolution_starts_the_summaries_rebuild_without_error(c, app):
    await c.post(f"{Q}/resolve", json={"option": 1})
    await app.state.services.summaries.wait_idle()
    assert (await c.get(f"{BID}/summaries")).json()["updating"] is False


async def test_the_server_words_each_option_and_the_origin(c):
    [q] = (await c.get(f"{BID}/conflicts")).json()
    assert q["meaning"] == "One document contradicts itself."
    assert {o["effect"] for o in q["options"]} == {"Closes the conflict. Both facts stay as they are."}


async def test_every_conflict_says_who_said_each_of_its_facts(c):
    """A voice for each fact, in the conflict's order, on the list, a resolve and a reopen (the sentences: tests/ledger/test_doc_changes.py)."""
    want = [{"fact_id": "f_q1", "doc_no": 0, "doc_label": "doc", "level": 0, "speaker": "", "side": "", "said": ""},
            {"fact_id": "f_d1", "doc_no": 0, "doc_label": "doc", "level": 0, "speaker": "", "side": "", "said": ""}]
    assert (await c.get(f"{BID}/conflicts")).json()[0]["voices"] == want
    assert (await c.post(f"{Q}/resolve", json={"option": 0})).json()["voices"] == want
    assert (await c.post(f"{Q}/reopen")).json()["voices"] == want


# --- the answer route and the view's new fields (DECISIONS 7.38, 7.39) ---------------------------------------------

async def test_the_view_has_a_question_sources_clashes_and_no_answer_yet(c):
    [q] = (await c.get(f"{BID}/conflicts")).json()
    assert q["question"] == "Which of these is right?" and q["exclusive"] == [] and q["asked"] is None and q["picks"] == []
    assert [(s["fact_id"], s["doc_label"], s["page"], s["said"]) for s in q["sources"]] == [("f_q1", "doc", "1", ""), ("f_d1", "doc", "1", "")]
    assert all(s["text"] for s in q["sources"]) and "run" not in q
    assert [(x["a"], x["b"], x["why"]) for x in q["clashes"]] == [(0, 1, "source")]  # one citation can win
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


async def test_answer_errors(c):
    assert (await c.post(f"{Q}/answer", json={})).json() == {"detail": "choose an option or give a custom answer"}
    assert (await c.post(f"{Q}/answer", json={"options": [], "text": " "})).status_code == 400
    assert (await c.post(f"{Q}/answer", json={"options": [2]})).json() == {"detail": "option must be between 0 and 1"}
    assert (await c.post(f"{Q}/answer", json={"options": [-1]})).status_code == 400
    assert (await c.post(f"{Q}/answer", json={"options": [1, 1]})).json() == {"detail": "an option was given twice"}
    assert (await c.post(f"{Q}/answer", json={"options": ["x"]})).status_code == 400
    assert (await c.post(f"{Q}/answer", json={"options": [0], "zzz": 1})).status_code == 400
    assert (await c.post(f"{BID}/conflicts/q:nope/answer", json={"options": [0]})).json() == {"detail": "no conflict q:nope"}
    assert (await c.get(f"{BID}/changes")).json() == []
    await c.post(f"{Q}/answer", json={"options": [1]})
    assert (await c.post(f"{Q}/answer", json={"options": [0]})).status_code == 409  # already answered: reopen first
