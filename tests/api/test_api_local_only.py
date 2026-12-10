"""Only this machine's own pages and tools may use the server: a request to another host name, or from a page of another site,
is refused with 403 before any route runs. The shared app (bid b1 with one document) is driven through the ASGI app with
explicit Host and Origin headers; there is no browser, proxy or running server."""

import pytest

from fact_extractor.api.local_only import NOT_LOCAL, OTHER_SITE, host_name
from fact_extractor.bid.manifest import Bid
from fact_extractor.ledger import Ledger
from fact_extractor.store import Layout

BID = "/api/bids/b1"


async def test_a_request_to_another_host_name_is_refused(c):
    r = await c.get("/api/status", headers={"host": "evil.example:8765"})
    assert r.status_code == 403 and r.json() == {"detail": NOT_LOCAL}


async def test_a_page_of_another_site_cannot_change_the_bid(c, root):
    before = len(Ledger(Bid(Layout(root), "b1")).log())
    r = await c.post(f"{BID}/facts/f_b1/restore", headers={"origin": "https://evil.example"})
    assert r.status_code == 403 and r.json() == {"detail": OTHER_SITE}
    assert len(Ledger(Bid(Layout(root), "b1")).log()) == before


async def test_a_null_origin_is_refused(c):
    r = await c.post("/api/bids", json={"name": "x"}, headers={"origin": "null"})
    assert r.status_code == 403 and r.json() == {"detail": OTHER_SITE}
    assert [b["bid_id"] for b in (await c.get("/api/bids")).json()] == ["b1"]


async def test_an_upload_from_another_site_is_refused_before_it_is_read(c):
    n = len((await c.get(BID)).json()["documents"])
    r = await c.post(f"{BID}/documents", params={"name": "a.txt"}, content=b"hello", headers={"origin": "http://localhost:9999"})
    assert r.status_code == 403 and r.json() == {"detail": OTHER_SITE}
    assert len((await c.get(BID)).json()["documents"]) == n == 1


@pytest.mark.parametrize("headers", [
    {},  # curl, the tests: no Origin
    {"host": "127.0.0.1:8765", "origin": "http://127.0.0.1:8765"},  # the built app
    {"host": "localhost:5173", "origin": "http://localhost:5173"},  # the vite dev proxy keeps Host
    {"host": "[::1]:8765"},
    {"host": "LOCALHOST:8765", "origin": "http://localhost:8765"},  # case does not matter
])
async def test_the_apps_own_pages_and_tools_get_through(c, headers):
    assert (await c.get("/api/status", headers=headers)).status_code == 200
    made = await c.post("/api/bids", json={"name": "made " + str(len(headers))}, headers=headers)
    assert made.status_code == 200, made.text


@pytest.mark.parametrize("headers", [
    {"host": "localhost:5173", "origin": "http://localhost:3000"},  # another local app
    {"host": "127.0.0.1:8765", "origin": "http://localhost:8765"},  # same port, another name: not exact
    {"host": "127.0.0.1:8765", "origin": "http://127.0.0.1:9999"},
])
async def test_a_page_of_another_local_app_is_refused(c, headers):
    r = await c.get("/api/status", headers=headers)
    assert r.status_code == 403 and r.json() == {"detail": OTHER_SITE}


def test_host_name_strips_the_port_and_keeps_ipv6_brackets():
    assert host_name("localhost:8765") == "localhost"
    assert host_name("[::1]:8765") == "[::1]"
    assert host_name("[::1]") == "[::1]"
    assert host_name(" 127.0.0.1:8765 ") == "127.0.0.1"
    assert host_name("LocalHost") == "localhost"
