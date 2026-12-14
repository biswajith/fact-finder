"""The company rules routes: list, add, change and delete, with the refusals the page shows."""

from apikit import client, create_app, make_services, settings_for

URL = "/api/company/rules"
BODY = {"name": "Price validity", "words": "Prices are valid for 90 days.", "approver": "VP of Sales", "no_exceptions": False, "on": True}


def app_of(tmp_path):
    return create_app(settings_for(tmp_path), make_services(tmp_path))


async def test_the_list_starts_empty(tmp_path):
    async with client(app_of(tmp_path)) as c:
        r = await c.get(URL)
    assert r.status_code == 200 and r.json() == {"rules": [], "approvers": [], "changed_at": ""}


async def test_add_change_list_and_delete(tmp_path):
    async with client(app_of(tmp_path)) as c:
        made = await c.post(URL, json=BODY)
        assert made.status_code == 200 and made.json()["id"] == "r1" and made.json()["edited_at"]
        await c.post(URL, json={**BODY, "name": "Payment", "approver": "vp of sales"})
        await c.post(URL, json={**BODY, "name": "Escrow", "approver": "", "no_exceptions": True, "on": False})
        got = (await c.get(URL)).json()
        assert [r["id"] for r in got["rules"]] == ["r1", "r2", "r3"]
        assert got["approvers"] == [{"role": "VP of Sales", "rules": 2}] and got["changed_at"]
        put = await c.put(f"{URL}/r1", json={**BODY, "approver": "CFO", "on": False})
        assert put.status_code == 200 and (put.json()["approver"], put.json()["on"]) == ("CFO", False)
        assert (await c.delete(f"{URL}/r2")).json() == {"ok": True}
        assert [r["id"] for r in (await c.get(URL)).json()["rules"]] == ["r1", "r3"]
        assert (await c.post(URL, json=BODY)).json()["id"] == "r4"


async def test_a_bad_rule_is_a_400_that_says_which_field(tmp_path):
    async with client(app_of(tmp_path)) as c:
        both = await c.post(URL, json={**BODY, "no_exceptions": True})
        neither = await c.post(URL, json={**BODY, "approver": ""})
        empty = await c.post(URL, json={**BODY, "name": " "})
        unknown = await c.post(URL, json={**BODY, "colour": "red"})
        assert [r.status_code for r in (both, neither, empty, unknown)] == [400, 400, 400, 400]
        assert "not both" in both.json()["detail"] and "needs an approver" in neither.json()["detail"]
        assert "name must not be empty" in empty.json()["detail"]
        assert (await c.get(URL)).json()["rules"] == []


async def test_an_unknown_rule_is_a_404_naming_it(tmp_path):
    async with client(app_of(tmp_path)) as c:
        put = await c.put(f"{URL}/r7", json=BODY)
        gone = await c.delete(f"{URL}/r7")
    assert (put.status_code, gone.status_code) == (404, 404)
    assert "r7" in put.json()["detail"] and "r7" in gone.json()["detail"]
