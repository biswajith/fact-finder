"""The bid's manifest (bid/manifest.py): creating a bid, listing bids, dates."""

from fact_extractor.bid.manifest import create_bid, list_bids, valid_date
from fact_extractor.store import Layout, read_json, write_json


def test_create_makes_a_unique_slug_and_an_atomic_manifest(tmp_path):
    layout = Layout(tmp_path)
    a = create_bid(layout, "Ulster County actuarial", "d")
    b = create_bid(layout, "Ulster County actuarial")
    assert (a.bid_id, b.bid_id) == ("ulster-county-actuarial", "ulster-county-actuarial-2")
    m = a.manifest()
    assert m.deal_id == "d" and m.documents == [] and m.precedence is None and m.team == []
    assert b.manifest().deal_id == b.bid_id
    assert not list(a.folder.glob(".*tmp"))
    assert create_bid(layout, "***").bid_id == "bid"


def test_create_keeps_the_customer_and_the_due_date(tmp_path):
    layout = Layout(tmp_path)
    a = create_bid(layout, "With", "d", customer=" Ulster County ", due="2026-09-02")
    assert (a.manifest().customer, a.manifest().due) == ("Ulster County", "2026-09-02")
    b = create_bid(layout, "Without")
    assert (b.manifest().customer, b.manifest().due) == ("", None)
    rows = {r["bid_id"]: r for r in list_bids(layout)}
    assert (rows["with"]["customer"], rows["with"]["due"], rows["without"]["customer"], rows["without"]["due"]) == (
        "Ulster County", "2026-09-02", "", None)
    raw = read_json(b.paths.manifest)
    del raw["customer"], raw["due"]  # a manifest made before these fields
    write_json(b.paths.manifest, raw)
    old = {r["bid_id"]: r for r in list_bids(layout)}["without"]
    assert (old["customer"], old["due"]) == ("", None)
    assert valid_date("2026-09-02") and not valid_date("2026-02-30") and not valid_date("9/2/2026")


def test_a_document_left_extracting_by_a_stopped_server_is_released(tmp_path):
    from fact_extractor.bid.intake import add_document, remove_document
    from fact_extractor.bid.manifest import INTERRUPTED, release_interrupted

    layout = Layout(tmp_path)
    bid = create_bid(layout, "Stopped")
    stuck = add_document(bid, b"The proposal is due 2026-09-02.\n", "notes.txt")
    kept = add_document(bid, b"Another note.\n", "other.txt")

    def mark(_m, d):
        d.status = "extracting"

    bid.change(stuck.no, mark)
    assert bid.document(stuck.no).done  # what made it stuck: it could not be removed or retyped

    assert release_interrupted(layout) == [("stopped", stuck.no)]
    d = bid.document(stuck.no)
    assert (d.status, d.error, d.done) == ("failed", INTERRUPTED, False)
    assert bid.document(kept.no).status != "failed"
    assert release_interrupted(layout) == []  # nothing left to release
    remove_document(bid, stuck.no)
    assert [x.no for x in bid.manifest().documents] == [kept.no]
