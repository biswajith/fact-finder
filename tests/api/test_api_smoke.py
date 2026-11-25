async def test_smoke(c):
    r = await c.get("/api/bids")
    assert r.status_code == 200, r.text
    print(r.json())
    r = await c.get("/api/bids/b1/facts")
    assert r.status_code == 200, r.text
    print(r.json()["total"])
