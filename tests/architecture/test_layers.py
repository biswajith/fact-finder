"""The layer rules (docs/rewrite/steps/02-foundation.md, "Tooling first").

They apply to the new packages. The old modules are exempt until the phase that deletes them;
`source.OLD_MODULES` lists them and only shrinks.

`goldset` (src/goldset) is a package of its own: it imports nothing from `fact_extractor`, and only the
`eval` layer imports it. It follows the same shape, typing and print rules.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from source import GOLDSET as GOLDSET_DIR
from source import LAYERS, LEAVES, NOT_YET_NEW, OLD_MODULES, PKG, files, goldset_files, is_new, layer_of, parse

NEW = files(new=True)
ID = [str(p.relative_to(PKG)) for p in NEW]


def _module_of(path: Path) -> list[str]:
    """The dotted package a file sits in, as parts: `read/pdf.py` -> [fact_extractor, read]."""
    if GOLDSET_DIR in path.parents:
        return ["goldset", *path.relative_to(GOLDSET_DIR).parts[:-1]]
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


@pytest.mark.parametrize("path", NEW, ids=ID)
def test_imports_go_downward_only(path: Path) -> None:
    layer = layer_of(path.relative_to(PKG))
    if layer is None and path.stem == "models":
        return  # the harness's names: a leaf that re-exports from domain/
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
                bad.append(f"{path.name}:{line} imports {name} (a higher layer)")
        else:
            bad.append(f"{path.name}:{line} imports {name}, an old module; new code never imports old modules")
    assert not bad, "\n".join(bad)


@pytest.mark.parametrize("path", NEW, ids=ID)
def test_only_the_named_layer_imports_a_sdk(path: Path) -> None:
    layer = layer_of(path.relative_to(PKG))
    bad = []
    for name, line in _imports(path):
        root = name.split(".")[0]
        if (root == "openai" or root.startswith("langchain")) and layer != "llm":
            bad.append(f"{path.name}:{line} imports {name}: only llm/ talks to a model SDK")
        if root in ("fastapi", "uvicorn", "starlette") and layer != "api":
            bad.append(f"{path.name}:{line} imports {name}: only api/ imports the web framework")
    assert not bad, "\n".join(bad)


@pytest.mark.parametrize("path", NEW, ids=ID)
def test_environment_is_read_only_in_settings(path: Path) -> None:
    if path.name == "settings.py" and path.parent == PKG:
        return
    bad = []
    for node in ast.walk(parse(path)):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "os" \
                and node.attr in ("environ", "getenv", "putenv"):
            bad.append(f"{path.name}:{node.lineno} reads os.{node.attr}")
    assert not bad, "\n".join(bad)


@pytest.mark.parametrize("path", NEW, ids=ID)
def test_no_print_outside_cli(path: Path) -> None:
    if layer_of(path.relative_to(PKG)) == "cli":
        return
    bad = [f"{path.name}:{n.lineno}" for n in ast.walk(parse(path))
           if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "print"]
    assert not bad, f"print() in {bad}"


def _banned_typing(path: Path) -> list[str]:
    """Every `Any`, `cast` and `type: ignore` a file writes."""
    source = path.read_text(encoding="utf-8")
    bad = []
    for n, text in enumerate(source.splitlines(), start=1):
        if "type: ignore" in text:
            bad.append(f"{path.name}:{n} type: ignore")
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Name) and node.id in ("Any", "cast"):
            bad.append(f"{path.name}:{node.lineno} {node.id}")
        elif isinstance(node, ast.Attribute) and node.attr in ("Any", "cast"):
            bad.append(f"{path.name}:{node.lineno} {node.attr}")
        elif isinstance(node, ast.alias) and node.name in ("Any", "cast"):
            bad.append(f"{path.name}: imports {node.name}")
    return bad


@pytest.mark.parametrize("path", NEW, ids=ID)
def test_no_any_cast_or_type_ignore(path: Path) -> None:
    bad = _banned_typing(path)
    assert not bad, "\n".join(bad)


GOLDSET = goldset_files()
GOLDSET_ID = [p.name for p in GOLDSET]


@pytest.mark.parametrize("path", GOLDSET, ids=GOLDSET_ID)
def test_goldset_imports_nothing_from_fact_extractor(path: Path) -> None:
    bad = [f"{path.name}:{line} imports {name}" for name, line in _imports(path) if name.split(".")[0] == "fact_extractor"]
    assert not bad, "\n".join(bad)


@pytest.mark.parametrize("path", GOLDSET, ids=GOLDSET_ID)
def test_goldset_has_no_any_cast_or_type_ignore(path: Path) -> None:
    bad = _banned_typing(path)
    assert not bad, "\n".join(bad)


@pytest.mark.parametrize("path", GOLDSET, ids=GOLDSET_ID)
def test_goldset_reads_the_environment_and_prints_only_in_its_cli(path: Path) -> None:
    if path.name == "cli.py":
        return
    bad = []
    for node in ast.walk(parse(path)):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "os":
            bad.append(f"{path.name}:{node.lineno} uses os.{node.attr}")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print":
            bad.append(f"{path.name}:{node.lineno} print()")
    assert not bad, "\n".join(bad)


@pytest.mark.parametrize("path", NEW, ids=ID)
def test_only_the_eval_layer_imports_goldset(path: Path) -> None:
    if layer_of(path.relative_to(PKG)) == "eval":
        return
    bad = [f"{path.name}:{line} imports {name}" for name, line in _imports(path) if name.split(".")[0] == "goldset"]
    assert not bad, "\n".join(bad)


def test_every_module_is_in_a_layer_or_on_the_old_list() -> None:
    """New code lands in a layer package. Anything else must be an old module still waiting for its phase."""
    stray = []
    for p in sorted(PKG.iterdir()):
        if p.name in ("__pycache__", "py.typed"):
            continue
        name = p.stem if p.is_file() else p.name
        rel = Path(p.name) if p.is_file() else Path(p.name, "x.py")
        if is_new(rel) or name in OLD_MODULES or name in NOT_YET_NEW:
            continue
        stray.append(p.name)
    assert not stray, f"{stray}: put new code in a layer package, or (for an old module) list it in source.OLD_MODULES"


def test_the_old_list_names_only_modules_that_exist() -> None:
    gone = [m for m in OLD_MODULES if not ((PKG / f"{m}.py").exists() or (PKG / m).is_dir())]
    assert not gone, f"{gone}: no longer exist; remove them from source.OLD_MODULES"
