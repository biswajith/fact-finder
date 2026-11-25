"""Shared by the architecture tests: which modules are new, which are old, and how to parse them."""

from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"
PKG = SRC / "fact_extractor"

# Imports flow downward only: a module may import its own layer and the ones before it.
LAYERS = (
    "domain", "text", "read", "playbooks", "llm", "store",
    "extract", "bid", "ledger", "summaries", "chat", "api", "cli", "eval",
)
# Modules every layer may import (they import no layer themselves).
LEAVES = ("settings",)

# The old modules, exempt from the rules until the phase that deletes them. This list only shrinks:
# a phase removes an entry when it deletes (or moves) the module. A module that is neither here nor
# in a layer package fails the layer test, so no new code can land outside the layers.
OLD_MODULES = frozenset({
    "__init__", "api", "bid", "bideval", "bidgroup", "chateval", "classify", "cli", "cutters",
    "evalsuite", "golden", "keyed", "ladder", "models", "normalize", "pdf", "prompts", "reissue",
    "relate", "results", "score", "speakers", "stability", "tagging", "units", "validate", "xref",
    "web",  # the whole package (web/*.py)
    "llm",  # llm.py until the llm/ package replaces it
})

# Layer packages that exist but are not yet ported to the new rules (removed when the package is).
NOT_YET_NEW: frozenset[str] = frozenset()


def is_new(rel: Path) -> bool:
    """A file inside a layer package (`domain/ids.py`), or a leaf module (`settings.py`)."""
    if len(rel.parts) == 1:
        return rel.stem in LEAVES
    return rel.parts[0] in LAYERS and rel.parts[0] not in NOT_YET_NEW


def layer_of(rel: Path) -> str | None:
    """The layer package a new file belongs to; None for a leaf module."""
    return rel.parts[0] if len(rel.parts) > 1 and rel.parts[0] in LAYERS else None


def files(*, new: bool) -> list[Path]:
    """The source files of the new layers (new=True) or of the old modules (new=False)."""
    out = []
    for p in sorted(PKG.rglob("*.py")):
        rel = p.relative_to(PKG)
        if "__pycache__" not in rel.parts and is_new(rel) == new:
            out.append(p)
    return out


def parse(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
