"""Test-only loaders for the golden fixtures (never imported from `src/`).

The fixtures were captured from the old code (phase 0 of the rewrite, see
docs/rewrite/steps/00-baselines.md). Small ones are plain `<kind>.json`; large ones are
`<kind>.json.gz`. `runs/` holds the Durham bid and the three runs it uses, in the layout the
old code reads (`runs/_bids/durham`, `runs/<doc>/<run>`), without page images or PDFs.

Later phases convert the old stored-run format here, so the new code never reads it.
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
