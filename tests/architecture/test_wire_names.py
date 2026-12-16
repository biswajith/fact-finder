"""Two wire classes with one name make FastAPI prefix both in openapi.json and break the generated TypeScript."""

from __future__ import annotations

import ast
from collections import defaultdict

from source import PKG, parse


def test_no_two_wire_classes_share_a_name() -> None:
    seen: dict[str, list[str]] = defaultdict(list)
    for path in sorted((PKG / "api").glob("wire*.py")):
        for node in parse(path).body:
            if isinstance(node, ast.ClassDef):
                seen[node.name].append(path.name)
    assert {n: f for n, f in seen.items() if len(f) > 1} == {}
