"""store/: the layout, safe paths, atomic writes, JSON lines, and the indexed result lookup."""

from __future__ import annotations

import itertools
import os
import threading
from pathlib import Path
from typing import Any

import pytest

from fact_extractor.domain.types import Json

from fact_extractor.store.fs import safe_join
from fact_extractor.store.results import DOCUMENT_FILES, source_file_name
from fact_extractor.store import (
    DamagedFile,
    Layout,
    ResultKey,
    ResultPaths,
    ResultStore,
    UnsafePath,
    append_jsonl,
    atomic_write,
    check_name,
    content_hash,
    read_json,
    read_json_or,
    read_jsonl,
    safe_name,
    scan_jsonl,
    version_of,
    write_json,
)


def test_names_are_one_plain_component() -> None:
    assert check_name("durham") == "durham" and check_name("a.b-c_d") == "a.b-c_d"
    for bad in ("", ".", "..", "../x", "a/b", "a b", ".hidden", "x..y", "a\\b"):
        with pytest.raises(UnsafePath):
            check_name(bad)


def test_safe_name_replaces_everything_else() -> None:
    assert safe_name("RFP24 0031 / v2") == "RFP24_0031___v2" and safe_name("..") == "_" and safe_name("a/b") == "a_b"


def test_safe_join_refuses_to_leave_the_root_even_through_a_symlink(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    (tmp_path / "outside").mkdir()
    os.symlink(tmp_path / "outside", root / "link")
    assert safe_join(root, "a", "b") == root.resolve() / "a" / "b"
    for parts in (("..", "outside"), ("a", "..", "..", "x"), ("link", "x")):
        with pytest.raises(UnsafePath):
            safe_join(root, *parts)


def test_atomic_write_replaces_the_file_whole_and_leaves_no_temp_file(tmp_path: Path) -> None:
    target = tmp_path / "deep" / "f.json"
    atomic_write(target, "one")
    atomic_write(target, b"two")
    assert target.read_text() == "two" and [p.name for p in target.parent.iterdir()] == ["f.json"]


def test_a_failed_write_keeps_the_old_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "f.json"
    atomic_write(target, "old")

    def boom(*_a: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        atomic_write(target, "new")
    assert target.read_text() == "old" and [p.name for p in tmp_path.iterdir()] == ["f.json"]


def test_json_round_trips_with_unicode_and_a_default(tmp_path: Path) -> None:
    p = tmp_path / "a.json"
    write_json(p, {"café": [1, None, True]})
    assert "café" in p.read_text(encoding="utf-8") and read_json(p) == {"café": [1, None, True]}
    assert read_json_or(tmp_path / "missing.json", []) == []
    p.write_text("{broken", encoding="utf-8")
    assert read_json_or(p, "fallback") == "fallback"


def test_jsonl_appends_and_reads_back_and_drops_a_torn_last_line(tmp_path: Path) -> None:
    p = tmp_path / "log" / "c.jsonl"
    assert read_jsonl(p) == []
    append_jsonl(p, {"n": 1})
    append_jsonl(p, {"n": 2})
    assert read_jsonl(p) == [{"n": 1}, {"n": 2}]
    with p.open("a", encoding="utf-8") as f:
        f.write('{"n": 3')  # the process died mid-line
    assert read_jsonl(p) == [{"n": 1}, {"n": 2}]
    p.write_text('{"n": 1}\nnot json\n{"n": 3}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="line 2"):
        read_jsonl(p)


def test_jsonl_appends_several_values_in_one_write_and_after_a_cut_line(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    syncs: list[int] = []
    real_fsync = os.fsync

    def counting(fd: int) -> None:
        syncs.append(fd)
        real_fsync(fd)

    monkeypatch.setattr("fact_extractor.store.fs.os.fsync", counting)
    p = tmp_path / "log" / "c.jsonl"
    append_jsonl(p)
    assert not p.exists() and not p.parent.exists()
    append_jsonl(p, {"n": 1}, {"n": 2})
    assert len(syncs) == 1 and read_jsonl(p) == [{"n": 1}, {"n": 2}]
    with p.open("a", encoding="utf-8") as f:
        f.write('{"n": 3')  # the process died mid-line
    append_jsonl(p, {"n": 4})
    assert read_jsonl(p, strict=False) == [{"n": 1}, {"n": 2}, {"n": 4}]


def test_scan_jsonl_names_the_damaged_lines_and_not_a_cut_last_line(tmp_path: Path) -> None:
    p = tmp_path / "c.jsonl"
    assert scan_jsonl(p) == ([], [])
    p.write_text('{"n":1}\nnot json\n{"n":3}\n{"n":', encoding="utf-8")
    assert scan_jsonl(p) == ([{"n": 1}, {"n": 3}], [2])


def test_the_layout_places_a_bid_and_a_result(tmp_path: Path) -> None:
    layout = Layout(tmp_path)
    bid = layout.bid("durham")
    assert bid.manifest == (tmp_path / "_bids" / "durham" / "bid.json").resolve()
    assert bid.facts.relative_to(bid.folder).as_posix() == "build/facts.json"
    assert bid.conflicts.name == "conflicts.json" and bid.report.parent.name == "build"
    assert (bid.groups.parent.name, bid.pairs.name) == ("answers", "pairs.json")
    assert bid.corrections.relative_to(bid.folder).as_posix() == "ledger/corrections.jsonl"
    assert bid.session("s1").relative_to(bid.folder).as_posix() == "chat/s1.jsonl"
    assert bid.file("rfp.pdf").parent == bid.files
    res = layout.result("RFP 1", "res_1")
    assert res.folder == (tmp_path / "_docs" / "RFP_1" / "res_1").resolve()
    assert (res.meta.name, res.units.name, res.labels.name, res.facts.name) == ("meta.json", "units.json", "labels.json", "facts.json")
    assert (res.report.name, res.relations.name, res.alignment.name) == ("report.json", "relations.json", "alignment.json")


def test_names_from_outside_cannot_leave_the_layout(tmp_path: Path) -> None:
    layout = Layout(tmp_path)
    for call in (lambda: layout.bid("../x"), lambda: layout.bid("a/b"), lambda: layout.bid("durham").file("../bid.json"),
                 lambda: layout.bid("durham").session(".."), lambda: layout.result("d", "../../x")):
        with pytest.raises(UnsafePath):
            call()
    assert layout.doc_folder("../../etc") == (tmp_path / "_docs" / ".._.._etc").resolve()  # made safe, not refused


def test_bid_ids_lists_the_bids_with_a_manifest(tmp_path: Path) -> None:
    layout = Layout(tmp_path)
    assert layout.bid_ids() == []
    write_json(layout.bid("b").manifest, {})
    layout.bid("empty").folder.mkdir(parents=True)
    assert layout.bid_ids() == ["b"]


# --- results ----------------------------------------------------------------------------------


def _store(tmp_path: Path) -> ResultStore:
    ids, clock = itertools.count(1), itertools.count(1)
    return ResultStore(Layout(tmp_path), now=lambda: f"2026-01-01T00:00:{next(clock):02d}+00:00", new_id=lambda: f"res_{next(ids)}")


KEY = ResultKey("rfp", content_hash(b"file"), version_of("units-10", "rfp@1"))


def test_a_saved_result_is_found_by_its_key_and_reads_back(tmp_path: Path) -> None:
    store = _store(tmp_path)
    assert store.find(KEY) is None
    saved = store.save(KEY, meta={"facts": 2, "pages": 5}, documents={"facts": [{"fact_id": "f_1"}], "units": [{"id": "p1.1"}]},
                       source=("RFP 24.pdf", b"%PDF-1"))
    found = store.find(KEY)
    assert found == saved and found.result_id == "res_1" and found.paths.folder.parent.name == "rfp"
    assert store.document(found, "facts") == [{"fact_id": "f_1"}]
    meta = store.meta(found)
    assert meta["facts"] == 2 and meta["sha256"] == KEY.sha256 and meta["version"] == KEY.version
    assert meta["source_file"] == "source.pdf" and found.paths.source("source.pdf").read_bytes() == b"%PDF-1"
    assert (tmp_path / "_docs" / "index.json").is_file()


def test_the_newest_result_for_a_key_wins(tmp_path: Path) -> None:
    store = _store(tmp_path)
    first = store.save(KEY, meta={}, documents={})
    second = store.save(KEY, meta={}, documents={})
    assert store.find(KEY) == second != first
    other = ResultKey("rfp", KEY.sha256, version_of("units-11", "rfp@1"))
    third = store.save(other, meta={}, documents={})
    assert store.latest("rfp", KEY.sha256) == third and store.find(KEY) == second


def test_one_playbook_version_does_not_orphan_the_others(tmp_path: Path) -> None:
    store = _store(tmp_path)
    rfp = store.save(ResultKey("a", "h1", version_of("units-10", "rfp@1")), meta={}, documents={})
    notes = store.save(ResultKey("b", "h2", version_of("units-10", "deal-notes@1")), meta={}, documents={})
    bumped = ResultKey("b", "h2", version_of("units-10", "deal-notes@2"))
    assert store.find(bumped) is None  # only the bumped playbook's results are stale
    assert store.find(ResultKey("a", "h1", version_of("units-10", "rfp@1"))) == rfp
    assert store.find(ResultKey("b", "h2", version_of("units-10", "deal-notes@1"))) == notes


def test_lookup_reads_the_index_and_does_not_scan_the_folders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = _store(tmp_path)
    for i in range(5):
        store.save(ResultKey(f"d{i}", "h", "v"), meta={}, documents={})

    def no_glob(*_a: object, **_k: object) -> list[Path]:
        raise AssertionError("a lookup scanned the folders")

    monkeypatch.setattr(Path, "glob", no_glob)
    monkeypatch.setattr(Path, "rglob", no_glob)
    assert store.find(ResultKey("d3", "h", "v")) is not None and store.latest("d4", "h") is not None


def test_a_result_whose_folder_was_deleted_is_not_found(tmp_path: Path) -> None:
    import shutil

    store = _store(tmp_path)
    saved = store.save(KEY, meta={}, documents={})
    shutil.rmtree(saved.paths.folder)
    assert store.find(KEY) is None


def test_a_failed_save_leaves_nothing_behind(tmp_path: Path) -> None:
    store = _store(tmp_path)
    with pytest.raises(ValueError, match="unknown result files"):
        store.save(KEY, meta={}, documents={"nonsense": 1})
    class Boom:
        pass

    with pytest.raises(TypeError):
        store.save(KEY, meta={}, documents={"facts": Boom()})  # type: ignore[dict-item]
    assert not (tmp_path / "_docs").exists() or not any((tmp_path / "_docs").iterdir())
    assert store.find(KEY) is None


def test_source_file_names_and_the_document_file_list() -> None:
    assert source_file_name("A B.PDF") == "source.pdf" and source_file_name("notes") == "source.txt"
    assert source_file_name("x.exe") == "source.txt" and source_file_name("sheet.xlsx") == "source.xlsx"
    assert DOCUMENT_FILES == ("units", "labels", "facts", "report", "relations", "alignment")
    assert content_hash(b"") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def test_stored_units_rebuild_the_tagged_document_exactly_and_a_missing_folder_gives_none(tmp_path: Path) -> None:
    from fact_extractor.domain.types import DocId, UnitId
    from fact_extractor.domain.units import Document, Unit
    from fact_extractor.read.tag import tag
    from fact_extractor.store.documents import load_tagged, tagged_from_rows, unit_rows

    units = (Unit(UnitId("k1"), "heading", "Scope", 1, "1", "Scope", None, "", ""),
             Unit(UnitId("k2"), "sentence", "We need it by June.", 1, "1", "Scope", (1.0, 2.0, 3.0, 4.0), "Ann", "buyer"),
             Unit(UnitId("k3"), "table_row", "Item: Uptime | Need: 99.9%", 11, "11", "Terms", None, "", ""))
    doc = tag(Document(DocId("notes-1"), units, 11))
    back = tagged_from_rows(unit_rows(doc), "notes-1", 11)
    assert back is not None and back.text == doc.text and back.pages == doc.pages
    assert back.anchors == doc.anchors and list(back.anchors) == list(doc.anchors)
    assert any(a.speaker and a.side == "buyer" for a in back.anchors.values())
    store = _store(tmp_path)
    saved = store.save(KEY, meta={"pages": 11}, documents={"units": unit_rows(doc)})
    loaded = load_tagged(saved.paths, "notes-1")
    assert loaded is not None and loaded.text == doc.text and loaded.anchors == doc.anchors
    assert load_tagged(Layout(tmp_path / "nope").result("x", "y"), "x") is None


def test_two_saves_at_once_both_stay_in_the_index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = _store(tmp_path)
    real = ResultStore._entries
    inside, go, first = threading.Event(), threading.Event(), threading.Lock()

    def slow(self: ResultStore) -> list[dict[str, Json]]:
        rows = real(self)
        if first.acquire(blocking=False):  # only the first caller waits, after reading
            inside.set()
            go.wait(2)
        return rows

    monkeypatch.setattr(ResultStore, "_entries", slow)
    key_a, key_b = ResultKey("a", "h1", "v"), ResultKey("b", "h2", "v")
    a = threading.Thread(target=store.save, args=(key_a,), kwargs={"meta": {}, "documents": {}})
    b = threading.Thread(target=store.save, args=(key_b,), kwargs={"meta": {}, "documents": {}})
    a.start()
    assert inside.wait(2)
    b.start()
    b.join(timeout=0.3)
    go.set()
    a.join()
    b.join()
    monkeypatch.setattr(ResultStore, "_entries", real)
    assert store.find(key_a) is not None and store.find(key_b) is not None


def test_a_failed_save_never_removes_another_result_of_the_document(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = _store(tmp_path)
    real = ResultStore._write_files
    gate, started = threading.Event(), threading.Event()
    k1, k2 = ResultKey("rfp", "h1", "v1"), ResultKey("rfp", "h1", "v2")

    def write(self: ResultStore, paths: ResultPaths, key: ResultKey, **kw: Any) -> None:
        if key == k1:
            started.set()
            gate.wait(2)
            raise OSError("disk full")
        real(self, paths, key, **kw)

    monkeypatch.setattr(ResultStore, "_write_files", write)
    failed: list[BaseException] = []

    def save_one() -> None:
        try:
            store.save(k1, meta={}, documents={})
        except OSError as e:
            failed.append(e)

    a = threading.Thread(target=save_one)
    a.start()
    assert started.wait(2)
    saved = store.save(k2, meta={}, documents={})
    gate.set()
    a.join()
    assert len(failed) == 1
    assert saved.paths.folder.is_dir() and store.find(k2) == saved


def test_a_damaged_index_is_refused_not_overwritten(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.save(KEY, meta={}, documents={})
    store.layout.index.write_text("{broken", encoding="utf-8")
    with pytest.raises(DamagedFile, match="is damaged"):
        store.save(ResultKey("other", "h", "v"), meta={}, documents={})
    assert store.layout.index.read_text(encoding="utf-8") == "{broken"
    with pytest.raises(DamagedFile, match="is damaged") as caught:
        store.find(KEY)
    assert caught.value.path == store.layout.index


def test_an_index_of_another_version_is_refused(tmp_path: Path) -> None:
    store = _store(tmp_path)
    write_json(store.layout.index, {"version": 2, "results": []})
    with pytest.raises(DamagedFile, match="version 2"):
        store.find(KEY)


def test_a_damaged_json_file_names_itself(tmp_path: Path) -> None:
    p = tmp_path / "x.json"
    p.write_text("{", encoding="utf-8")
    with pytest.raises(DamagedFile, match="x.json is damaged") as caught:
        read_json(p)
    assert caught.value.path == p
    p.write_bytes(b"\xff\xfe")
    with pytest.raises(DamagedFile, match="x.json is damaged"):
        read_json(p)


def test_read_json_or_still_gives_the_default_for_a_damaged_file(tmp_path: Path) -> None:
    p = tmp_path / "x.json"
    p.write_text("{", encoding="utf-8")
    assert read_json_or(p, {"d": 1}) == {"d": 1}
    assert read_json_or(tmp_path / "missing.json", {"d": 2}) == {"d": 2}


def test_a_damaged_line_of_a_strict_log_names_the_file_and_the_line(tmp_path: Path) -> None:
    p = tmp_path / "corrections.jsonl"
    p.write_text('{"n": 1}\nnot json\n{"n": 3}\n', encoding="utf-8")
    with pytest.raises(DamagedFile, match="corrections.jsonl is damaged: line 2 is not JSON"):
        read_jsonl(p)
    assert read_jsonl(p, strict=False) == [{"n": 1}, {"n": 3}]
