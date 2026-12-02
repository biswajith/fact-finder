"""Test-only loaders for the golden fixtures (never imported from `src/`).

The fixtures were captured from the old code (phase 0 of the rewrite, see
25f8f7c:docs/rewrite/steps/00-baselines.md). Small ones are plain `<kind>.json`; large ones are
`<kind>.json.gz`. `runs/` holds the Durham bid and the three runs it uses, in the layout the
old code reads (`runs/_bids/durham`, `runs/<doc>/<run>`), without page images or PDFs.

`new_runs_copy` converts that old format into the layout of `store/layout.py` (`_bids/<bid>/` and `_docs/<doc>/<result>/`),
so the new code never reads the old one: this is the only place that knows both.
"""

from __future__ import annotations

import gzip
import json
import shutil
from pathlib import Path
from typing import Any

GOLDEN = Path(__file__).resolve().parent
RUNS = GOLDEN / "runs"


def path(kind: str) -> Path:
    """The file of fixture `kind`, `.json` or `.json.gz` (whichever exists)."""
    for suffix in (".json", ".json.gz"):
        p = GOLDEN / f"{kind}{suffix}"
        if p.is_file():
            return p
    raise FileNotFoundError(f"no golden fixture {kind!r} in {GOLDEN}")


def read(kind: str) -> Any:
    p = path(kind)
    opener = gzip.open if p.suffix == ".gz" else open
    with opener(p, "rt", encoding="utf-8") as f:
        return json.load(f)


def write(kind: str, obj: Any, gz: bool = False) -> Path:
    """Write fixture `kind` (used by `tests/golden/capture.py` only), replacing the other form."""
    for old in (GOLDEN / f"{kind}.json", GOLDEN / f"{kind}.json.gz"):
        old.unlink(missing_ok=True)
    text = json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    p = GOLDEN / (f"{kind}.json.gz" if gz else f"{kind}.json")
    if gz:
        with gzip.GzipFile(p, "wb", mtime=0) as f:  # mtime 0: the same bytes every time
            f.write(text.encode("utf-8"))
    else:
        p.write_text(text, encoding="utf-8")
    return p


def runs_copy(dest: str | Path) -> Path:
    """A writable copy of `runs/` under `dest`; returns the copy (the runs root the old code takes)."""
    out = Path(dest) / "runs"
    shutil.copytree(RUNS, out)
    return out


# --- the old layout -> the new one (test-only: converter code never goes in src/) ---------------------------


def _read_json(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def _write(p: Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _convert_result(old: Path, new: Path, doc: dict, bid_id: str) -> dict:
    """One old `<doc>/<run>` folder as a new `_docs/<doc>/<result>` folder; returns its index row."""
    meta = _read_json(old / "meta.json")
    new.mkdir(parents=True)
    facts = _read_json(old / "facts.json")
    for f in facts:  # the extraction call of a fact is `origin` now, not `source_call`
        if "source_call" in f:
            f["origin"] = f.pop("source_call")
    _write(new / "facts.json", facts)
    units = _read_json(old / "units.json")
    for u in units:  # the line the model saw is rebuilt from the unit
        u.pop("line", None)
    _write(new / "units.json", units)
    for name in ("labels", "report", "relations", "alignment"):
        if (old / f"{name}.json").is_file():
            shutil.copyfile(old / f"{name}.json", new / f"{name}.json")
    if meta.get("source_file") and (old / meta["source_file"]).is_file():  # the PDFs are not kept in the fixtures
        shutil.copyfile(old / meta["source_file"], new / meta["source_file"])
    row = {"doc_id": meta["doc_id"], "sha256": meta["pdf_sha256"], "version": f"converted/{meta['playbook']}",
           "result_id": new.name, "created": meta["created"]}
    head = {k: meta[k] for k in ("deal_id", "run_id", "facts", "pages", "playbook", "source_name", "source_file") if k in meta}
    _write(new / "meta.json", {**head, **{k: row[k] for k in ("doc_id", "sha256", "version", "created")}})
    return row


def new_runs_copy(dest: str | Path) -> Path:
    """The Durham bid and its three results in the new layout, under `dest/runs`; returns the runs root. `build/` is left
    out: it is rebuilt from the results."""
    root = Path(dest) / "runs"
    old_bid = RUNS / "_bids" / "durham"
    bid = root / "_bids" / "durham"
    manifest = _read_json(old_bid / "bid.json")
    rows = []
    for d in manifest["documents"]:
        old_run = RUNS / d.pop("run")
        d["result"] = old_run.name
        d["file"] = d["file"].removeprefix("files/")
        from fact_extractor.store import safe_name

        rows.append(_convert_result(old_run, root / "_docs" / safe_name(d["doc_id"]) / old_run.name, d, "durham"))
    _write(bid / "bid.json", manifest)
    (bid / "files").mkdir(parents=True)
    for f in (old_bid / "files").iterdir():
        shutil.copyfile(f, bid / "files" / f.name)
    for name in ("groups", "pairs"):
        _write(bid / "answers" / f"{name}.json", _read_json(old_bid / f"{name}.json"))
    _write(bid / "ledger" / "summaries.json", _read_json(old_bid / "workspace" / "summaries.json"))
    _write(root / "_docs" / "index.json", {"version": 1, "results": rows})
    return root
