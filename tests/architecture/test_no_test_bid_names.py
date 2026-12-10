"""No prompt, playbook or source file of the app names a test bid, its buyer or its notes' firm (CLAUDE.md: general, never
tuned to one RFP). Tests and evals may name them; the app may not."""

from __future__ import annotations

import re

from source import PKG

# The test bids, their buyers, their notes' firm. No word boundary: a name glued into a longer word still counts.
NAMED = re.compile(r"durham|ulster|caldera|info-?tech|oracle|springfield", re.I)
# File (relative to the package) -> why it may name one. Empty: say it in general words.
ALLOWED: dict[str, str] = {}
FILES = sorted(p for p in PKG.rglob("*") if p.suffix in (".md", ".py") and "__pycache__" not in p.parts
               and "static" not in p.relative_to(PKG).parts)


def test_no_app_file_names_a_test_bid() -> None:
    bad = []
    for path in FILES:
        rel = str(path.relative_to(PKG))
        if rel in ALLOWED:
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            bad += [f"{rel}:{number} names {m.group(0)}: say it in general words" for m in NAMED.finditer(line)]
    assert FILES and not bad, "\n".join(bad)
