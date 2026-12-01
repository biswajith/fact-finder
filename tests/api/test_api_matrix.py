"""The compliance matrix routes: draft with a scripted model, the team's decisions and their undo, the workbook.
Offline. The bid is the one the matrix tests read (tests/bid/test_matrix.py)."""

import sys
from pathlib import Path

from apikit import client, make_services, settings_for

from fact_extractor.api.app import create_app
from fact_extractor.summaries import SummaryService

sys.path.insert(0, str(Path(__file__).parents[1] / "bid"))
from test_matrix import read_bid  # noqa: E402


async def test_the_routes_draft_decide_undo_and_export(tmp_path):
    bid, model = await read_bid(tmp_path)
    app = create_app(settings_for(tmp_path), make_services(tmp_path, summaries=SummaryService(model)))
    url = f"/api/bids/{bid.bid_id}/matrix"
    async with client(app) as c:
        before = (await c.get(url)).json()
        assert before["plan"]["calls"] == 3 and before["rows"] == [] and model.asked == []
        got = (await c.post(f"{url}/draft")).json()
        assert len(model.asked) == 3 and got["plan"]["calls"] == 0
        assert list(got["places"]) == ["Section 1", "Section 2", "whole", "none"]
        terms = next(b for b in got["blocks"] if b["label"] == "5. Terms")
        got = (await c.post(f"{url}/decide", json={"what": "block", "key": terms["key"], "targets": ["none"]})).json()
        assert [r["ref"] for r in got["outside"]] == ["5. Terms"]
        bad = await c.post(f"{url}/decide", json={"what": "block", "key": terms["key"], "targets": ["Section 9"]})
        assert bad.status_code == 400
        req = next(b for b in got["blocks"] if b["label"] == "3. Requirements")
        got = (await c.post(f"{url}/decide", json={"what": "add", "block": req["key"], "text": "Train ten drivers.",
                                                   "targets": ["Section 1"]})).json()
        added = next(r for r in got["rows"] if r["origin"] == "team")
        assert added["place"] == {"targets": ["Section 1"], "status": "confirmed", "cite": "", "why": ""}
        got = (await c.post(f"{url}/decide", json={"what": "answer", "key": added["key"], "answer": "comply"})).json()
        assert next(r for r in got["rows"] if r["key"] == added["key"])["answer"] == "comply"
        changes = (await c.get(f"/api/bids/{bid.bid_id}/changes")).json()
        first = next(ch for ch in changes if ch["op"] == "matrix" and ch["fields"]["what"] == "block")
        assert first["description"] == "Compliance matrix: placed a block: 5. Terms"
        await c.post(f"/api/bids/{bid.bid_id}/changes/{first['id']}/undo")
        got = (await c.get(url)).json()
        assert got["outside"] == []
        sheet = await c.get(f"/api/bids/{bid.bid_id}/matrix.xlsx")
        assert sheet.status_code == 200 and sheet.headers["content-type"].startswith("application/vnd.openxml")
