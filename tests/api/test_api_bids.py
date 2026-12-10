"""The bid routes: status, list, create, read, change and delete a bid; the customer, due date, team and precedence; and that
a bid ID that is not one is refused before it makes a path. Offline: the models are scripted."""

import asyncio
import json
import threading
from dataclasses import replace

import pytest
from apikit import client
from apikit_bids import NOTES, make_app, upload, wait_job
from briefkit import read_bid

from fact_extractor.bid.jobs import Outcome
from fact_extractor.domain.categories import CATEGORIES
from fact_extractor.settings import Settings
from fact_extractor.store import SOURCE_SUFFIXES


@pytest.fixture
def root(tmp_path):
    return tmp_path / "runs"


@pytest.fixture
def app(root):
    return make_app(root)


@pytest.fixture
async def c(app):
    async with client(app) as c:
        yield c


# --- status ---------------------------------------------------------------------------------


async def test_status_names_the_model_and_whether_a_key_is_set_but_never_the_key(root, monkeypatch):
    secret = "sk-test-secret-0123456789"
    monkeypatch.setenv("OPENAI_API_KEY", secret)
    settings = Settings.load()
    assert settings.has_api_key
    app = make_app(root)
    app.state.settings = replace(settings, runs_dir=root)
    async with client(app) as c:
        r = await c.get("/api/status")
    assert r.status_code == 200
    assert r.json() == {"model": settings.model, "has_key": True, "runs_folder": str(root)}
    assert secret not in r.text and secret not in str(dict(r.headers))


async def test_status_without_a_key(c, root):
    r = await c.get("/api/status")
    assert r.status_code == 200 and r.json()["has_key"] is False and r.json()["runs_folder"] == str(root)
    assert set(r.json()) == {"model", "has_key", "runs_folder"}


async def test_labels_name_every_category_and_accepted_file_type(c):
    r = await c.get("/api/labels")
    assert r.status_code == 200
    body = r.json()
    assert [x["code"] for x in body["categories"]] == list(CATEGORIES)
    names = {x["code"]: x["name"] for x in body["categories"]}
    assert names["DECIDER"] == "Decider or influencer" and names["B"] == "Buyer information"
    assert body["accepted"] == list(SOURCE_SUFFIXES)


# --- list, create, read, patch ---------------------------------------------------------------


async def test_the_list_is_empty_until_a_bid_is_made(c):
    r = await c.get("/api/bids")
    assert r.status_code == 200 and r.json() == []


async def test_create_list_get_and_patch(c, root):
    made = (await c.post("/api/bids", json={"name": "Ulster County", "deal_id": "d1"})).json()
    assert made["bid_id"] == "ulster-county" and made["deal_id"] == "d1" and made["order"] == [] and made["run"] == ""
    assert {"name", "description", "role", "spoken"} <= set(made["playbooks"][0]) and "rfp" in [p["name"] for p in made["playbooks"]]
    assert {p["name"]: p["label"] for p in made["playbooks"]}["qa-addendum"] == "Q&A addendum"
    assert (await c.post("/api/bids", json={"name": " "})).status_code == 400
    assert (await c.post("/api/bids", json={})).status_code == 400  # no name at all
    assert (await c.post("/api/bids", json={"name": "x", "colour": "red"})).status_code == 400  # a field the API does not know
    [row] = (await c.get("/api/bids")).json()
    assert set(row) == {"bid_id", "name", "customer", "due", "run", "documents", "facts", "modified", "open_conflicts", "state", "reading", "status_line", "pinned"} and row["documents"] == 0
    assert (await c.get("/api/bids/ulster-county")).json() == made
    got = (await c.patch("/api/bids/ulster-county", json={"name": "Renamed", "team": [{"name": " Tom Okafor "}, {"name": "tom okafor"}]})).json()
    assert got["name"] == "Renamed" and got["team"] == [{"name": "Tom Okafor", "role": ""}]
    assert got["bid_id"] == "ulster-county"  # the ID does not follow the name
    assert (await c.patch("/api/bids/ulster-county", json={"name": ""})).status_code == 400
    assert (await c.patch("/api/bids/ulster-county", json={"team": [{"nom": "x"}]})).status_code == 400
    assert (await c.patch("/api/bids/ulster-county", json={"colour": "red"})).status_code == 400
    assert (await c.patch("/api/bids/ulster-county", json={"precedence": ["ghost"]})).status_code == 400
    assert (await c.get("/api/bids/ulster-county")).json()["name"] == "Renamed"  # the refused changes left it


async def test_a_patch_with_nothing_in_it_changes_nothing(c):
    made = (await c.post("/api/bids", json={"name": "Ulster", "customer": "Albany", "due": "2026-09-02"})).json()
    r = await c.patch("/api/bids/ulster", json={})
    assert r.status_code == 200 and r.json() == made


async def test_a_second_bid_of_the_same_name_gets_its_own_id_and_the_list_is_newest_first(c):
    first = (await c.post("/api/bids", json={"name": "Ulster"})).json()["bid_id"]
    second = (await c.post("/api/bids", json={"name": "Ulster", "deal_id": " d2 "})).json()
    assert (first, second["bid_id"], second["deal_id"]) == ("ulster", "ulster-2", "d2")
    assert [r["bid_id"] for r in (await c.get("/api/bids")).json()] == ["ulster-2", "ulster"]


async def test_a_bid_has_a_customer_a_due_date_and_a_team_with_roles(c, root):
    plain = (await c.post("/api/bids", json={"name": "Plain"})).json()
    assert (plain["customer"], plain["due"], plain["team"]) == ("", None, [])
    made = (await c.post("/api/bids", json={"name": "Ulster", "customer": " Ulster County ", "due": "2026-09-02"})).json()
    assert (made["customer"], made["due"]) == ("Ulster County", "2026-09-02")
    rows = {r["bid_id"]: r for r in (await c.get("/api/bids")).json()}
    assert (rows["ulster"]["customer"], rows["ulster"]["due"], rows["plain"]["due"]) == ("Ulster County", "2026-09-02", None)
    for bad in ("09/02/2026", "2026-02-30", "soon"):
        r = await c.post("/api/bids", json={"name": "Bad", "due": bad})
        assert r.status_code == 400 and r.json()["detail"] == "the due date must be YYYY-MM-DD"
        assert (await c.patch("/api/bids/ulster", json={"due": bad})).status_code == 400
    assert not (root / "_bids" / "bad").exists()  # a refused create makes no bid
    assert (await c.get("/api/bids/ulster")).json()["due"] == "2026-09-02"  # a refused change leaves it
    got = (await c.patch("/api/bids/ulster", json={"customer": "Albany", "due": "2026-10-01"})).json()
    assert (got["customer"], got["due"]) == ("Albany", "2026-10-01")
    assert (await c.patch("/api/bids/ulster", json={"due": None})).json()["due"] is None
    team = [{"name": "Tom Okafor", "role": " Bid manager "}, {"name": "Priya Raman"}]
    got = (await c.patch("/api/bids/ulster", json={"team": team})).json()
    assert got["team"] == [{"name": "Tom Okafor", "role": "Bid manager"}, {"name": "Priya Raman", "role": ""}]
    other = (await c.patch("/api/bids/ulster", json={"name": "Renamed"})).json()  # another field leaves the team as it was
    assert other["team"] == got["team"] and other["customer"] == "Albany"
    assert (await c.patch("/api/bids/ulster", json={"team": [{"name": "x", "role": 3}]})).status_code == 400
    assert (await c.patch("/api/bids/ulster", json={"customer": 3})).status_code == 400
    assert (await c.patch("/api/bids/ulster", json={"team": []})).json()["team"] == []


async def test_an_old_manifest_without_the_new_fields_still_loads(c, root):
    await c.post("/api/bids", json={"name": "Old"})
    path = root / "_bids" / "old" / "bid.json"
    m = json.loads(path.read_text())
    for key in ("customer", "due"):
        m.pop(key)
    m["team"] = [{"name": "Tom Okafor"}]
    path.write_text(json.dumps(m))
    got = (await c.get("/api/bids/old")).json()
    assert (got["customer"], got["due"], got["team"]) == ("", None, [{"name": "Tom Okafor", "role": ""}])
    [row] = (await c.get("/api/bids")).json()
    assert (row["customer"], row["due"]) == ("", None)


async def test_precedence_names_each_document_of_the_bid_once_and_can_be_cleared(c):
    await c.post("/api/bids", json={"name": "Ulster"})
    await upload(c, "ulster", "deal.md", NOTES)
    await upload(c, "ulster", "other.md", b"# Other\n\nA point.\n")
    assert (await c.patch("/api/bids/ulster", json={"precedence": ["deal", "other", "deal"]})).status_code == 400  # twice
    assert (await c.patch("/api/bids/ulster", json={"precedence": ["ghost"]})).status_code == 400  # not in the bid
    assert (await c.get("/api/bids/ulster")).json()["precedence"] is None
    assert (await c.patch("/api/bids/ulster", json={"precedence": ["other", "deal"]})).json()["precedence"] == ["other", "deal"]
    assert (await c.patch("/api/bids/ulster", json={"precedence": ["other"]})).json()["precedence"] == ["other"]  # a part is allowed
    assert (await c.patch("/api/bids/ulster", json={"precedence": []})).json()["precedence"] is None
    assert (await c.patch("/api/bids/ulster", json={"precedence": ["deal"]})).status_code == 200
    assert (await c.patch("/api/bids/ulster", json={"precedence": None})).json()["precedence"] is None


# --- delete ---------------------------------------------------------------------------------


async def test_delete_removes_the_bid_and_its_files(c, root):
    await c.post("/api/bids", json={"name": "Ulster"})
    assert (await upload(c, "ulster", "deal.md", NOTES)).status_code == 200
    assert (root / "_bids" / "ulster").is_dir()
    assert (await c.delete("/api/bids/ulster")).json() == {"ok": True}
    assert not (root / "_bids" / "ulster").exists()
    assert (await c.get("/api/bids/ulster")).status_code == 404
    assert (await c.get("/api/bids")).json() == []
    assert (await c.delete("/api/bids/ulster")).status_code == 404  # already gone
    assert (await c.delete("/api/bids/never-was")).status_code == 404


async def test_a_bid_that_is_being_read_is_not_deleted_until_the_job_ends(app, c, root):
    await c.post("/api/bids", json={"name": "Ulster"})
    release = threading.Event()

    def work(say):
        release.wait(5)
        return Outcome("done", "_bids/ulster")

    job = app.state.services.jobs.submit("ulster", work)
    r = await c.delete("/api/bids/ulster")
    assert r.status_code == 409 and r.json()["detail"] == "the bid is being read: wait for the job to finish"
    assert (root / "_bids" / "ulster").is_dir() and (await c.get("/api/bids/ulster")).status_code == 200
    release.set()
    assert (await wait_job(c, job))["status"] == "done"
    assert (await c.delete("/api/bids/ulster")).json() == {"ok": True}


async def test_another_bids_job_does_not_stop_a_delete(app, c):
    await c.post("/api/bids", json={"name": "Ulster"})
    await c.post("/api/bids", json={"name": "Albany"})
    release = threading.Event()
    app.state.services.jobs.submit("albany", lambda say: (release.wait(5), Outcome("done", ""))[1])
    try:
        assert (await c.delete("/api/bids/ulster")).json() == {"ok": True}
    finally:
        release.set()


# --- a bid ID that is not one --------------------------------------------------------------

# Each of these is refused by the ID check (404 "no such bid") on every route that names a bid. The forms with a slash never
# reach a bid route: no route matches, so a read is a 404 and a write is a 405; nothing is made either way.
BAD_IDS = ["nope", "%2E%2E", "UPPER", "a%20b", ".hidden", "-x", "x" * 90, "x" * 82]
SLASHED = ["a%2Fb", "..%2Fx", "a/b", "..", "../x"]


def routes(bid):
    base = f"/api/bids/{bid}"
    return [
        ("GET", base, {}), ("PATCH", base, {"json": {}}), ("DELETE", base, {}),
        ("POST", f"{base}/documents", {"params": {"name": "a.md"}, "content": b"# x\n"}),
        ("PATCH", f"{base}/documents/1", {"json": {"confirmed": True}}), ("DELETE", f"{base}/documents/1", {}),
        ("GET", f"{base}/documents/1/lines", {}), ("POST", f"{base}/documents/1/speakers/suggest", {}),
        ("POST", f"{base}/plan", {}), ("POST", f"{base}/process", {"json": {"confirm": True}}),
        ("POST", f"{base}/relations/r1/reject", {}), ("POST", f"{base}/groups/g1/ungroup", {}),
        ("GET", f"{base}/facts", {}),
    ]


@pytest.mark.parametrize("bid", BAD_IDS)
async def test_a_bid_id_that_is_not_a_bid_is_a_404_on_every_route(c, root, bid):
    for method, url, kw in routes(bid):
        r = await c.request(method, url, **kw)
        assert r.status_code == 404 and r.json() == {"detail": "no such bid"}, (method, url, r.status_code, r.text)
    assert (await c.get("/api/bids")).json() == []
    assert not (root / "_bids").exists() or not list((root / "_bids").iterdir())


@pytest.mark.parametrize("bid", SLASHED)
async def test_a_bid_id_with_a_slash_or_dots_reaches_no_bid(c, root, tmp_path, bid):
    (tmp_path / "x").mkdir()
    (root / "_bids").mkdir(parents=True, exist_ok=True)
    for method, url, kw in routes(bid):
        r = await c.request(method, url, **kw)
        assert r.status_code in (404, 405), (method, url, r.status_code)
        assert "bid_id" not in r.text and "documents" not in r.text
    assert (await c.get("/api/bids")).json() == []
    assert list((root / "_bids").iterdir()) == [] and list((tmp_path / "x").iterdir()) == []


async def test_a_bid_id_is_checked_even_when_a_folder_of_that_name_exists(c, root):
    (root / "_bids" / "Upper").mkdir(parents=True)
    (root / "_bids" / "Upper" / "bid.json").write_text("{}")
    assert (await c.get("/api/bids/Upper")).status_code == 404


async def test_a_bid_id_of_the_longest_length_is_still_a_bid(c):
    name = "a" * 81
    assert (await c.post("/api/bids", json={"name": name})).json()["bid_id"] == name
    assert (await c.get(f"/api/bids/{name}")).status_code == 200
    assert (await c.get(f"/api/bids/{name}x")).status_code == 404  # one more than the check allows



async def test_the_bids_list_does_not_hold_up_other_requests_while_a_bid_is_locked(root):
    bid = read_bid(root, conflict=True)
    held, release, state = threading.Event(), threading.Event(), {"released": False}

    def hold_the_lock():
        with bid.lock:
            held.set()
            release.wait(1.0)
            state["released"] = True

    thread = threading.Thread(target=hold_the_lock)
    thread.start()
    async with client(make_app(root)) as c:
        await asyncio.to_thread(held.wait, 2)
        listing = asyncio.create_task(c.get("/api/bids"))
        await asyncio.sleep(0)
        r = await c.get("/api/status")
        answered_while_held = not state["released"]
        release.set()
        done = await listing
    thread.join(2)
    assert r.status_code == 200 and answered_while_held  # status answered while the lock was still held
    assert done.status_code == 200 and done.json()[0]["open_conflicts"] == 1
