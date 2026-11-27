"""One job per function (docs/rewrite/steps/09-one-job-per-function.md, "The check").

The limits are enforced on the new packages and on `src/goldset`. The old modules are only reported (run with `-s` to see the
report): each phase that replaces them splits their offenders.
"""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass
from pathlib import Path

import pytest
from allowlist import ALLOWED
from source import PKG, files, goldset_files, parse

MAX_LINES = 60
MAX_BRANCHES = 10
MAX_DEPTH = 4
MAX_NESTED_LINES = 10
MAX_PARAMS = 7
MAX_POSITIONAL = 3  # beyond this many, a parameter must be keyword-only

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
BRANCH = (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.match_case, ast.BoolOp)
NEST = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With, ast.AsyncWith, ast.Match)


@dataclass(frozen=True)
class Breach:
    path: str
    function: str
    limit: str
    detail: str

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.path, self.function, self.limit)


def _body_lines(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    body = fn.body
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
            and isinstance(body[0].value.value, str):
        body = body[1:]
    if not body:
        return 0
    return (fn.end_lineno or body[-1].lineno) - body[0].lineno + 1


def _own_nodes(fn: ast.AST) -> list[ast.AST]:
    """The nodes of a function body, without those of the functions defined inside it."""
    out: list[ast.AST] = []
    stack: list[ast.AST] = [c for c in ast.iter_child_nodes(fn)]
    while stack:
        node = stack.pop()
        out.append(node)
        if isinstance(node, (*FUNCTIONS, ast.Lambda, ast.ClassDef)):
            continue
        stack.extend(ast.iter_child_nodes(node))
    return out


def _depth(node: ast.AST, level: int = 0) -> int:
    """The deepest nesting of compound statements. An `elif` is part of its `if`, not a level deeper."""
    deepest = level
    elif_of = node.orelse[0] if isinstance(node, ast.If) and len(node.orelse) == 1 else None
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (*FUNCTIONS, ast.ClassDef)):
            continue
        step = 1 if isinstance(child, NEST) and child is not elif_of else 0
        deepest = max(deepest, _depth(child, level + step))
    return deepest


def _params(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[int, int]:
    a = fn.args
    positional = [*a.posonlyargs, *a.args]
    if positional and positional[0].arg in ("self", "cls"):
        positional = positional[1:]
    total = len(positional) + len(a.kwonlyargs) + (a.vararg is not None) + (a.kwarg is not None)
    return total, len(positional)


def _walk(node: ast.AST, prefix: str, nested: bool) -> list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef, bool]]:
    out: list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef, bool]] = []
    for child in ast.iter_child_nodes(node):
        if isinstance(child, FUNCTIONS):
            name = f"{prefix}{child.name}"
            out.append((name, child, nested))
            out += _walk(child, f"{name}.", True)
        elif isinstance(child, ast.ClassDef):
            out += _walk(child, f"{prefix}{child.name}.", nested)
        else:
            out += _walk(child, prefix, nested)
    return out


def breaches(path: Path) -> list[Breach]:
    rel = os.path.relpath(path, PKG)  # goldset files read `../goldset/x.py`
    found: list[Breach] = []
    for name, fn, nested in _walk(parse(path), "", False):
        lines = _body_lines(fn)
        if nested and lines > MAX_NESTED_LINES:
            found.append(Breach(rel, name, "nested", f"{lines} lines (a nested def may have {MAX_NESTED_LINES})"))
        if not nested and lines > MAX_LINES:
            found.append(Breach(rel, name, "lines", f"{lines} lines (limit {MAX_LINES})"))
        branches = sum(isinstance(n, BRANCH) for n in _own_nodes(fn))
        if branches > MAX_BRANCHES:
            found.append(Breach(rel, name, "branches", f"{branches} branches (limit {MAX_BRANCHES})"))
        depth = _depth(fn)
        if depth > MAX_DEPTH:
            found.append(Breach(rel, name, "depth", f"nesting {depth} (limit {MAX_DEPTH})"))
        total, positional = _params(fn)
        if total > MAX_PARAMS or positional > MAX_POSITIONAL:
            found.append(Breach(rel, name, "params",
                                f"{total} parameters, {positional} positional (limit {MAX_PARAMS}, {MAX_POSITIONAL} positional)"))
    return found


NEW = [*files(new=True), *goldset_files()]
OLD = files(new=False)


def test_new_packages_keep_the_shape() -> None:
    bad = [b for p in NEW for b in breaches(p) if b.key not in ALLOWED]
    assert not bad, "\n".join(f"{b.path}: {b.function}: {b.detail}" for b in bad)


def test_the_allowlist_holds_only_real_exceptions() -> None:
    live = {b.key for p in [*NEW, *OLD] for b in breaches(p)}
    stale = [k for k in ALLOWED if k not in live]
    reasonless = [k for k, why in ALLOWED.items() if len(why.strip()) < 15]
    assert not stale, f"{stale}: these functions now pass; remove the entries"
    assert not reasonless, f"{reasonless}: every entry needs a written reason"


def test_old_modules_are_reported(capsys: pytest.CaptureFixture[str]) -> None:
    """Not a failure: the offenders of the old modules, until their phase splits them."""
    found = [b for p in OLD for b in breaches(p)]
    with capsys.disabled():
        print(f"\nfunction shape, old modules (not enforced): {len(found)} breaches in "
              f"{len({b.path for b in found})} files")
        for b in sorted(found, key=lambda b: (b.path, b.function)):
            print(f"  {b.path}: {b.function}: {b.detail}")
