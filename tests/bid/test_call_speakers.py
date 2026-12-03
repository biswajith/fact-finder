"""How a bid uses who speaks and which side they are on: the proposal, readiness, levels, and the stored answers."""

import pytest
from bidkit import new_bid
from conftest import ScriptedClient, who_answer

from fact_extractor import playbooks
from fact_extractor.bid import intake, process
from fact_extractor.bid.levels import level_of
from fact_extractor.api.views import document_view
from fact_extractor.bid.manifest import BidDocument, Speaker
from fact_extractor.extract import speakers

HEADER = """Meeting: Kickoff
Date: 2026-03-02
Attendees:
  Ann Lee - Fenwick Advisory, Principal (the town's selection advisor)
  Bo Kim - Town of Marlow, Finance Director
  Cy Day - Northgate Systems
  Di Fox
  +1 555 010 0199 (joined by phone)

[00:00:01] Ann Lee: Welcome all. Fenwick set this call up for the town.
[00:00:09] Bo Kim: Thanks. We want to hear the plan.
[00:00:15] Cy Day: Happy to walk through it.
[00:00:20] Di Fox: Same here.
[00:00:30] +1 555 010 0199: Hello, can you hear me?
"""


MODEL = {
    "Ann Lee": {"side": "other", "organisation": "Fenwick Advisory", "acts_for": "buyer", "reason": "advisor"},
    "Bo Kim": {"side": "buyer", "organisation": "Town of Marlow", "acts_for": "", "reason": "the town"},
    "Cy Day": {"side": "buyer", "organisation": "Northgate Systems", "acts_for": "", "reason": "wrongly"},
    "Di Fox": {"side": "unknown", "organisation": "", "acts_for": "", "reason": "no sign"},
}


def test_proposal_order_team_list_then_model_then_b_fact():
    inf = {"speakers": [{"id": s, "name": s} for s in ("Ann Lee", "Bo Kim", "Cy Day", "Di Fox", "Ed Roe")]}
    got = {s.id: s for s in intake.propose_speakers(inf, [{"name": "Cy Day"}], ["Ask Ed Roe."], model=MODEL)}
    assert (got["Cy Day"].proposed, got["Cy Day"].why) == ("ours", "team list")
    assert (got["Ann Lee"].proposed, got["Ann Lee"].why, got["Ann Lee"].acts_for) == ("other", "model: advisor", "buyer")
    assert (got["Bo Kim"].proposed, got["Bo Kim"].organisation) == ("buyer", "Town of Marlow")
    assert (got["Di Fox"].proposed, got["Di Fox"].why) == ("unknown", "none")  # model said unknown
    assert (got["Ed Roe"].proposed, got["Ed Roe"].why) == ("buyer", "B fact")
    also = {s.id: s for s in intake.propose_speakers({"speakers": [{"id": "Ed Roe", "name": "Ed Roe"}]}, [], ["Ask Ed Roe."],
                                                      model={"Ed Roe": MODEL["Ann Lee"]})}
    assert also["Ed Roe"].proposed == "other"  # the model beats a B fact


def test_other_is_ready_and_level_3_without_unclear_and_unknown_stays_unclear():
    pb = playbooks.load("call-transcript")
    call = BidDocument(1, "c", "1_c.txt", "c.txt", "sha", playbook="call-transcript", confirmed=True, issue_date="2026-03-02",
                       speakers_confirmed=True, voices={}, speakers=[Speaker("a", "a", side="other"), Speaker("b", "b", side="buyer")])
    assert intake.ready(call) == []
    assert level_of(pb, ["other"]) == (3, [])
    assert level_of(pb, ["other", "ours"]) == (3, [])
    assert level_of(pb, ["other", "buyer"]) == (2, [])
    assert level_of(pb, ["other", "unknown"]) == (3, ["unclear"])
    assert level_of(pb, ["unknown"]) == (3, ["unclear"])


async def test_the_stored_answer_re_proposes_and_a_confirmed_call_is_never_changed(tmp_path):
    bid = new_bid(tmp_path, "Marlow", "m")
    doc = intake.add_document(bid, HEADER.encode(), "call.txt")
    intake.update_document(bid, doc.no, playbook="call-transcript")
    assert intake.ready(bid.document(doc.no))[:1] == ["type not confirmed"] and bid.document(doc.no).voices is None
    doc = await process.read_voices(bid, doc.no, ScriptedClient(who_answer))
    assert all(s.proposed == "unknown" for s in doc.speakers) and doc.prompts == {"who": speakers.who_prompt()}
    assert "prompts" not in document_view(doc).model_dump()  # an internal record, not part of the API
    assert bid.document(doc.no).prompts == {"who": speakers.who_prompt()}  # kept by the manifest
    doc = intake.set_speaker_model(bid, doc.no, MODEL)
    got = {s.name: s for s in doc.speakers}
    assert got["Ann Lee"].proposed == "other" and got["Ann Lee"].organisation == "Fenwick Advisory"
    intake.update_document(bid, doc.no, confirmed=True)
    bid.edit(lambda m: setattr(m, "team", [{"name": "Cy Day"}]))
    doc = intake.refresh_speakers(bid, doc.no)  # the team list changes the proposal without a new call
    assert {s.name: s.proposed for s in doc.speakers}["Cy Day"] == "ours"
    intake.update_document(bid, doc.no, speakers=[{"name": s.name, "side": "other"} for s in doc.speakers], speakers_confirmed=True)
    again = intake.set_speaker_model(bid, doc.no, {})
    assert again.speakers_model == MODEL and {s.side for s in again.speakers} == {"other"}
    with pytest.raises(ValueError):
        intake.update_document(bid, doc.no, speakers=[{"name": "Ann Lee", "side": "third"}])
    assert intake.set_voices(bid, doc.no, {}).voices == again.voices  # confirmed: the voices stay
