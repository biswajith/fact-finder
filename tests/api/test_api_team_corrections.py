"""Team corrections against documents through the API (DECISIONS 7.5): the value under review with its conflict, the value's
history with who, when, why and the document that retired it, and the Changes feed's document row that lists the
corrections it met. The bids are built offline from stored results (tests/teamkit.py)."""


import pytest
from apikit import client, create_app, make_services, settings_for

from teamkit import REASON, RFP, Kit, addendum, award, said

ADDED = "2026-12-05T09:29:34Z"


def stating(tmp_path, monkeypatch):
    """The RFP gives the award as 8 Jan; the team sets 2 Jan; then Addendum 1 (issued before the change) states 22 Jan with
    no link to the RFP: the documents disagree, the addendum replaces nothing, and its only news is the team correction."""
    k = Kit(tmp_path, monkeypatch)
    k.read(RFP, [said("RFP", "p1.1", "Award on 2027-01-08", "award.date", "2027-01-08")])
    k.ledger.set_value("award.date", "2027-01-02", "decision", reason=REASON)
    k.at(ADDED).read(addendum("2026-11-03", ADDED), [said("ADD", "p1.4", "Award on 2027-01-22", "award.date", "2027-01-22")])
    return k


async def _app(tmp_path):
    root = tmp_path / "runs"
    return create_app(settings_for(root), make_services(root))


@pytest.fixture
async def asked(tmp_path, monkeypatch):
    k = award(tmp_path, monkeypatch)  # Addendum 1 replaces the RFP's award date; it was issued before the team's change
    async with client(await _app(tmp_path)) as c:
        yield c, f"/api/bids/{k.bid.bid_id}", k


async def _value(c, base, key="award.date"):
    return next(v for v in (await c.get(f"{base}/values")).json()["values"] if v["key"] == key)


async def _doc_row(c, base):
    return next(r for r in (await c.get(f"{base}/changes")).json() if r["id"] == "doc:2")


async def test_a_value_under_review_names_its_team_conflict_and_the_conflict_offers_the_three_choices(asked):
    c, base, k = asked
    [team] = k.team()
    v = await _value(c, base)
    assert (v["value"], v["status"], v["review"]) == ("2027-01-02", "under_review", team["id"])
    [conflict] = [x for x in (await c.get(f"{base}/conflicts")).json() if x["origin"] == "team"]
    assert [o["label"] for o in conflict["options"]] == ["Use the document", "Keep ours", "Ask the buyer"]


async def test_a_document_whose_only_news_is_a_team_correction_has_a_row_that_lists_it(tmp_path, monkeypatch):
    k = stating(tmp_path, monkeypatch)
    async with client(await _app(tmp_path)) as c:
        f = (await _doc_row(c, f"/api/bids/{k.bid.bid_id}"))["fields"]
    assert len(f["corrections"]) == 1


async def test_setting_the_value_under_review_again_keeps_ours_and_the_value_is_decided(asked):
    c, base, k = asked
    got = await c.put(f"{base}/values/award.date", json={"value": "2027-01-02", "reason": "checked with the buyer"})
    assert got.status_code == 200
    assert (got.json()["value"], got.json()["status"], got.json()["review"]) == ("2027-01-02", "decided", None)


async def test_use_the_document_retires_the_team_value_into_its_history_and_the_feed_says_so(asked):
    c, base, k = asked
    [team] = k.team()
    assert (await c.post(f"{base}/conflicts/{team['id']}/answer", json={"options": [0]})).status_code == 200
    assert (await _value(c, base))["earlier"][-1]["retired_by"] == "Addendum 1"


async def _due_row(c, base):
    return [r for r in (await c.get(f"{base}/changes")).json() if r["id"] == "due:"]


async def test_the_due_date_row_says_who_won_and_the_other_date_comes_back_both_ways(tmp_path, monkeypatch):
    k = Kit(tmp_path, monkeypatch)
    k.read(RFP, [said("RFP", "p1.1", "Award on 2027-01-08", "award.date", "2027-01-08")])
    k.at("2026-12-02T09:00:00Z").read(addendum("2026-11-03", "2026-12-02T09:00:00Z"), [
        said("ADD", "p1.4", "Bids are due 2027-03-03", "proposal.due", "2027-03-03")])
    m = k.bid.manifest()
    assert m.due is None
    async with client(await _app(tmp_path)) as c:
        base = f"/api/bids/{k.bid.bid_id}"
        assert await _due_row(c, base) == []  # nothing was typed: nothing competes
        m.due, m.due_set_at = "2027-04-01", "2026-12-01T10:00:00Z"  # typed the day before the upload
        k.bid.save(m)
        [row] = await _due_row(c, base)
        assert row["fields"]["title"] == "Due date: typed 2027-04-01 \u2192 document 2027-03-03 (uploaded 2026-12-02)"
        assert (row["fields"]["action"], row["at"]) == ("Keep the typed date", "2026-12-02T09:00:00Z")
        assert "Addendum 1 uploaded on 2026-12-02, after the date was typed on 2026-12-01" in row["description"]
        assert (await c.post(f"{base}/changes/due:/undo")).status_code == 200  # keep the typed date: stamped now
        [row] = await _due_row(c, base)
        assert row["fields"]["title"].startswith("Due date: document 2027-03-03 (uploaded 2026-12-02) \u2192 typed 2027-04-01")
        assert row["fields"]["action"] == "Use the document's date"
        assert row["undoable"] is False  # it has its own action, not Undo
        assert (await c.post(f"{base}/changes/due:/undo")).status_code == 200  # and back to the document's
        [row] = await _due_row(c, base)
        assert row["fields"]["action"] == "Keep the typed date" and k.bid.manifest().due == "2027-04-01"
