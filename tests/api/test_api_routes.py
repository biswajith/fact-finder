"""Every bid-scoped route, taken from the app's own OpenAPI schema: an unknown bid and a bid ID that tries to leave the runs
folder are a 404, and no route is left out of the per-router tests."""

import re
from pathlib import Path

import pytest
from apikit import make_services, settings_for
from apikit_facts import ALL_NO_BID

from fact_extractor.api.app import ROUTERS, create_app

ESCAPES = [*dict.fromkeys(["nope", "..", "B1", "a b", ".hidden", "x" * 90, "%2e%2e", "..%2f..%2fetc", *ALL_NO_BID])]


def routes(app):
    out = []
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            out.append((method.upper(), path))
    return sorted(out)


def test_every_route_belongs_to_a_router_with_a_test_file():
    app = create_app(settings_for(Path("/nonexistent")), make_services(Path("/nonexistent")))
    names = {r.routes[0].endpoint.__module__.rsplit(".", 1)[-1] for r in ROUTERS if r.routes}
    assert names == {"bids", "briefing", "documents", "jobs", "facts", "matrix", "conflicts", "values", "changes", "relations", "overview",
                     "pages", "exhibits", "chat", "outlines", "dev", "static", "home_chat", "arrangement", "cards", "company", "policy"}
    tests = Path(__file__).parent
    for name in names:
        assert (tests / f"test_api_{name}.py").is_file(), name
    assert len(routes(app)) >= 40


def _filled(path: str, bid: str) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: bid if m.group(1) == "bid" else "1", path)


@pytest.mark.parametrize("bid", ESCAPES)
async def test_a_bid_that_does_not_exist_or_escapes_is_404_on_every_route(c, app, renderer, bid):
    known = set(routes(app))
    for method, path in routes(app):
        if "{bid}" not in path:
            continue
        if bid == ".." and (method, _filled(path, bid).replace("/bids/../", "/")) in known:
            continue  # the client folds `/api/bids/../chat` into `/api/chat`, a route of its own
        r = await c.request(method, _filled(path, bid), json={} if method in ("POST", "PUT", "PATCH") else None)
        # a slash in the ID reaches no route: a read is the JSON 404, a write is 405 from the catch-all
        assert r.status_code in (404, 405), (method, path, bid, r.status_code)
        if r.status_code == 404:
            assert set(r.json()) == {"detail"}, (method, path, bid)
    assert renderer.calls == [] and app.state.services.chat.chat_calls == []  # no page rendered, no model called
