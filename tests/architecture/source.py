"""Shared by the architecture tests: which modules are in a layer, and how to parse them."""

from __future__ import annotations

import ast
import functools
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"
PKG = SRC / "fact_extractor"

# Imports flow downward only: a module may import its own layer and the ones before it.
LAYERS = (
    "domain", "text", "read", "playbooks", "llm", "store", "company",
    "extract", "bid", "structure", "ledger", "summaries", "matrix", "outline", "chat", "eval", "api", "cli",
)
# Modules every layer may import (they import no layer themselves).
LEAVES = ("settings", "models")  # `models` holds the names the harness imports (decision 8)
SINGLE_FILE_LAYERS = ("cli",)

def in_layers(rel: Path) -> bool:
    """A file inside a layer package (`domain/ids.py`), or a leaf module (`settings.py`)."""
    if len(rel.parts) == 1:
        return rel.stem in LEAVES or rel.stem in SINGLE_FILE_LAYERS
    return rel.parts[0] in LAYERS


def layer_of(rel: Path) -> str | None:
    """The layer package a file belongs to; None for a leaf module."""
    if len(rel.parts) == 1 and rel.stem in SINGLE_FILE_LAYERS:
        return rel.stem
    return rel.parts[0] if len(rel.parts) > 1 and rel.parts[0] in LAYERS else None


def files() -> list[Path]:
    """The source files of the layers."""
    out = []
    for p in sorted(PKG.rglob("*.py")):
        rel = p.relative_to(PKG)
        if "__pycache__" not in rel.parts and in_layers(rel):
            out.append(p)
    return out


@functools.cache
def parse(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
