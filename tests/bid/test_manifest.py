"""The bid's manifest (bid/manifest.py): creating a bid, listing bids, dates."""

import threading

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


def test_a_document_without_added_at_counts_from_its_files_time_and_without_a_file_is_left_out(tmp_path):
    import os

    from fact_extractor.bid.manifest import added_times

    bid = create_bid(Layout(tmp_path), "Times")
    raw = bid.manifest().to_json()
    raw["documents"] = [{"no": 1, "doc_id": "KEPT", "file": "1_k.pdf", "file_name": "k.pdf", "added_at": "2026-11-01T00:00:00Z"},
                        {"no": 2, "doc_id": "FILE", "file": "2_f.pdf", "file_name": "f.pdf"},
                        {"no": 3, "doc_id": "NONE", "file": "3_n.pdf", "file_name": "n.pdf"}]
    write_json(bid.paths.manifest, raw)
    bid.put_file("2_f.pdf", b"x")
    os.utime(bid.paths.file("2_f.pdf"), (1796463000, 1796463000))  # 2026-12-05T09:30:00Z
    assert added_times(bid, bid.manifest()) == {"KEPT": "2026-11-01T00:00:00Z", "FILE": "2026-12-05T09:30:00Z"}


def test_two_threads_changing_the_manifest_keep_both_changes(tmp_path):
    from fact_extractor.bid import intake

    bid = create_bid(Layout(tmp_path), "Two writers", "d")
    one = intake.add_document(bid, b"one", "one.txt")
    two = intake.add_document(bid, b"two", "two.txt")
    inside, go = threading.Event(), threading.Event()

    def slow(m, d):
        d.label = "A"
        inside.set()
        go.wait(2)

    a = threading.Thread(target=bid.change, args=(one.no, slow))
    b = threading.Thread(target=bid.change, args=(two.no, lambda m, d: setattr(d, "label", "B")))
    a.start()
    assert inside.wait(2)
    b.start()
    b.join(timeout=0.3)
    go.set()
    a.join()
    b.join()
    docs = {d.no: d.label for d in bid.manifest().documents}
    assert docs == {one.no: "A", two.no: "B"}
