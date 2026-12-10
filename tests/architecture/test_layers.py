"""The layer rules (25f8f7c:docs/rewrite/steps/02-foundation.md, "Tooling first").

They apply to every module in a layer package and to the leaf modules.
"""

from __future__ import annotations

import ast
from pathlib import Path

from source import LAYERS, LEAVES, PKG, files, in_layers, layer_of, parse

NEW = files()


def _module_of(path: Path) -> list[str]:
    """The dotted package a file sits in, as parts: `read/pdf.py` -> [fact_extractor, read]."""
    rel = path.relative_to(PKG)
    return ["fact_extractor", *rel.parts[:-1]]


def _imports(path: Path) -> list[tuple[str, int]]:
    """Every absolute module a file imports, with the line (relative imports resolved)."""
    out: list[tuple[str, int]] = []
    package = _module_of(path)
    for node in ast.walk(parse(path)):
        if isinstance(node, ast.Import):
            out += [(a.name, node.lineno) for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package[: len(package) - (node.level - 1)]
                name = ".".join([*base, *([node.module] if node.module else [])])
            else:
                name = node.module or ""
            out.append((name, node.lineno))
            # `from fact_extractor import units` imports the submodule `units`
            if name == "fact_extractor":
                out += [(f"fact_extractor.{a.name}", node.lineno) for a in node.names]
    return out


def _rel(path: Path) -> str:
    return str(path.relative_to(PKG))


def _downward_breaks(path: Path) -> list[str]:
    layer = layer_of(path.relative_to(PKG))
    if layer is None and path.stem == "models":
        return []  # the harness's names: a leaf that re-exports from domain/
    mine = LAYERS.index(layer) if layer else -1
    bad = []
    for name, line in _imports(path):
        parts = name.split(".")
        if parts[0] != "fact_extractor" or len(parts) == 1:
            continue
        target = parts[1]
        if target in LEAVES:
            continue
        if target in LAYERS and (PKG / target).is_dir():
            if LAYERS.index(target) > mine:
                bad.append(f"{_rel(path)}:{line} imports {name} (a higher layer)")
        else:
            bad.append(f"{_rel(path)}:{line} imports {name}, an old module; new code never imports old modules")
    return bad


def _sdk_breaks(path: Path) -> list[str]:
    layer = layer_of(path.relative_to(PKG))
    bad = []
    for name, line in _imports(path):
        root = name.split(".")[0]
        if (root == "openai" or root.startswith("langchain")) and layer != "llm":
            bad.append(f"{_rel(path)}:{line} imports {name}: only llm/ talks to a model SDK")
        if root in ("fastapi", "uvicorn", "starlette") and layer != "api":
            bad.append(f"{_rel(path)}:{line} imports {name}: only api/ imports the web framework")
    return bad


def _environment_breaks(path: Path) -> list[str]:
    if path.name == "settings.py" and path.parent == PKG:
        return []
    return [f"{_rel(path)}:{node.lineno} reads os.{node.attr}" for node in ast.walk(parse(path))
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "os"
            and node.attr in ("environ", "getenv", "putenv")]


def _print_breaks(path: Path) -> list[str]:
    if layer_of(path.relative_to(PKG)) == "cli":
        return []
    return [f"{_rel(path)}:{n.lineno} print()" for n in ast.walk(parse(path))
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "print"]


def _banned_typing(path: Path) -> list[str]:
    """Every `Any`, `cast` and `type: ignore` a file writes."""
    source = path.read_text(encoding="utf-8")
    bad = []
    for n, text in enumerate(source.splitlines(), start=1):
        if "type: ignore" in text:
            bad.append(f"{_rel(path)}:{n} type: ignore")
    for node in ast.walk(parse(path)):
        if isinstance(node, ast.Name) and node.id in ("Any", "cast"):
            bad.append(f"{_rel(path)}:{node.lineno} {node.id}")
        elif isinstance(node, ast.Attribute) and node.attr in ("Any", "cast"):
            bad.append(f"{_rel(path)}:{node.lineno} {node.attr}")
        elif isinstance(node, ast.alias) and node.name in ("Any", "cast"):
            bad.append(f"{_rel(path)}: imports {node.name}")
    return bad


def test_imports_go_downward_only() -> None:
    bad = [b for path in NEW for b in _downward_breaks(path)]
    assert not bad, "\n".join(bad)


def test_only_the_named_layer_imports_a_sdk() -> None:
    bad = [b for path in NEW for b in _sdk_breaks(path)]
    assert not bad, "\n".join(bad)


def test_environment_is_read_only_in_settings() -> None:
    bad = [b for path in NEW for b in _environment_breaks(path)]
    assert not bad, "\n".join(bad)


def test_no_print_outside_cli() -> None:
    bad = [b for path in NEW for b in _print_breaks(path)]
    assert not bad, "\n".join(bad)


def test_no_any_cast_or_type_ignore() -> None:
    bad = [b for path in NEW for b in _banned_typing(path)]
    assert not bad, "\n".join(bad)


def test_every_module_is_in_a_layer() -> None:
    """New code lands in a layer package (or is a leaf module)."""
    stray = []
    for p in sorted(PKG.iterdir()):
        if p.name in ("__pycache__", "py.typed"):
            continue
        name = p.stem if p.is_file() else p.name
        rel = Path(p.name) if p.is_file() else Path(p.name, "x.py")
        if name == "__init__" or in_layers(rel):  # the package root re-exports the harness's names
            continue
        stray.append(p.name)
    assert not stray, f"{stray}: put new code in a layer package"
