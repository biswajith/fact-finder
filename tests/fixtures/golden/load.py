"""Test-only loaders for the golden fixtures (never imported from `src/`).

The fixtures were captured from the old code (phase 0 of the rewrite, see
25f8f7c:docs/rewrite/steps/00-baselines.md). Small ones are plain `<kind>.json`; large ones are
`<kind>.json.gz`. `runs/` holds the Durham bid and the three results it uses, in the current layout of `store/layout.py`
(`_bids/<bid>/` and `_docs/<doc>/<result>/`; converted once from the old one, so `version` reads `converted/<playbook>`),
without page images or PDFs. `new_runs_copy` copies it.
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


def new_runs_copy(dest: str | Path) -> Path:
    """The Durham bid and its three results, stored in the current layout (`store/layout.py`), copied to `dest/runs`; returns
    the runs root. `build/` is not stored: it is rebuilt from the results."""
    root = Path(dest) / "runs"
    shutil.copytree(RUNS, root, dirs_exist_ok=True)  # `dest/runs` may already hold another bid (made-up ones in tests)
    return root
