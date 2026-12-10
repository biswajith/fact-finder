"""A field the schema declares for the pages that read it is sent only when the stored record has it: declaring it adds no key
(`wire.Wire.sparse`). The JSON of a fact, a conflict, a value, a change and a chat message is what the records are."""

import pytest
from apikit import client

from fact_extractor.api.wire import (ChangeView, ChatMessageView, CitationView, ConflictAnswerView, FactOriginalView, FactView,
                                     PlanningView, RelationView, ToolStepView, TotalsView)

BID = "/api/bids/b1"
FACT = {"fact_id": "f1", "category": "Requirement", "text": "Bids are due March 5."}
ORIGINAL = {"text": "Bids are due March 3."}
RELATION = {"id": "r1", "kind": "REPLACES", "from": {"doc_id": "a", "unit": "p1.1", "fact_id": "f1"},
            "to": {"doc_id": "b", "unit": "p1.2", "fact_id": ""}}


def sent(model, record):
    """What the API sends for `record`: the response model's JSON, by alias, as FastAPI writes it."""
    return model.model_validate(record).model_dump(mode="json", by_alias=True)


@pytest.fixture
async def c(app):
    async with client(app) as c:
        yield c


def test_a_fact_without_the_declared_fields_is_sent_without_them():
    out = sent(FactView, FACT)
    for name in FactView.sparse:
        assert name not in out, name
    assert out["status"] == "valid" and out["flags"] == []  # fields declared before keep their defaults


def test_a_fact_with_them_is_sent_as_stored():
    record = {**FACT, "relations": [RELATION], "votes": ["a"], "agreement": "3 of 3", "playbook": "rfp", "conflicts": ["c1"],
              "problems": ["p"], "replaced_by": "f2", "stale": "later", "original": ORIGINAL,
              "resolution": {"conflict_id": "c1", "label": "L", "text": "T", "at": "2026-01-01"}}
    out = sent(FactView, record)
    assert {k: out[k] for k in record} == record  # the relation's "from" stays "from"; its absent "rejected" stays absent


def test_what_an_edit_changed_is_sent_as_stored_and_nothing_more():
    assert sent(FactOriginalView, ORIGINAL) == ORIGINAL
    assert sent(FactOriginalView, {"flags": [], "note": None}) == {"flags": [], "note": None}


def test_a_relation_without_rejected_is_sent_without_it():
    assert "rejected" not in sent(RelationView, RELATION)
    assert sent(RelationView, {**RELATION, "rejected": True})["rejected"] is True


def test_a_citation_is_sent_with_a_speaker_only_when_it_has_one():
    cite = {"id": "p1.1", "doc_id": "d"}
    assert "speaker" not in sent(CitationView, cite) and "side" not in sent(CitationView, cite)
    assert sent(CitationView, {**cite, "speaker": "Ann", "side": "buyer"})["speaker"] == "Ann"


def test_a_change_is_sent_with_the_words_only_when_it_has_them():
    out = sent(ChangeView, {"id": "c1", "op": "edit"})
    for name in ChangeView.sparse:
        assert name not in out, name
    answer = {"id": "c2", "op": "resolve", "choice": "A", "picks": [{"label": "A", "effects": ["x"]}], "effects": ["x"]}
    assert sent(ChangeView, answer)["picks"] == [{"label": "A", "effects": ["x"]}]


def test_a_chat_message_is_sent_with_a_plan_and_tools_only_when_it_has_them():
    out = sent(ChatMessageView, {"role": "user", "text": "hi"})
    for name in ChatMessageView.sparse:
        assert name not in out, name
    plan = {"status": "approved", "steps": [{"step": "s", "done": True}], "changes": [{"op": "edit", "id": "f1"}]}
    assert sent(PlanningView, {"changes": []}) == {"changes": []}
    step = {"name": "search", "label": "Searched", "ok": True}
    assert sent(ToolStepView, step) == step
    reply = {"role": "assistant", "id": "m1", "tools": [{**step, "args": {"q": 1}, "summary": "ok"}], "planning": plan}
    assert sent(ChatMessageView, reply)["planning"] == plan


def test_an_answer_and_a_session_total_leave_out_what_the_record_lacks():
    answer = {"option": 1, "label": "L", "text": "T", "at": "now"}
    assert sent(ConflictAnswerView, answer) == answer
    assert sent(ConflictAnswerView, {**answer, "options": [0, 1]})["options"] == [0, 1]
    assert sent(TotalsView, {}) == {}
    assert sent(TotalsView, {"llm_calls": 2, "cost_usd": 0.5}) == {"llm_calls": 2, "cost_usd": 0.5}


async def test_the_responses_of_the_routes_send_no_key_the_records_lack(c):
    """On a real bid: a fact nothing touched, a conflict, a value list and the change an edit made."""
    fact = (await c.get(f"{BID}/facts/f_b1")).json()
    assert not {"relations", "playbook", "replaced_by", "stale"} & set(fact)  # the stored fact has none of these
    assert fact["votes"] == [] and "agreement" in fact and fact["original"] is None  # and has these: they are sent as stored
    await c.patch(f"{BID}/facts/f_b1", json={"text": "one"})
    edited = (await c.get(f"{BID}/facts/f_b1")).json()
    assert edited["original"] == {"text": "Buyer is the County"} and edited["edited"] is True
    [entry] = (await c.get(f"{BID}/changes")).json()
    assert not {"choice", "picks", "effects", "conflict_title", "value_name", "undone_at", "undone_source", "description"} & set(entry)
    assert entry["fact_page"] and entry["before"] == {"text": "Buyer is the County"}
    [q] = (await c.get(f"{BID}/conflicts")).json()
    assert q["resolution"] is None and q["asked"] is None
    done = (await c.post(f"{BID}/conflicts/q:f_q1/answer", json={"options": [1]})).json()
    assert done["resolution"]["option"] == 1 and "options" not in done["resolution"]
    answered = (await c.get(f"{BID}/changes")).json()[0]
    assert answered["conflict_title"] == "Due date is given twice" and answered["picks"][0]["effects"] == answered["effects"]
