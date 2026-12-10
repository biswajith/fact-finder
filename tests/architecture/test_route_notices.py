"""A route that writes to the ledger tells the card runner (`svc.changed(ledger)`), or is named here as one that does not.

The writing methods are read from `ledger/service.py`: every public `Ledger` method that reaches `_append`, through the methods
it calls on `self`. The routes are every function in `api/*.py` decorated with `@router.<verb>`.
"""

from __future__ import annotations

import ast
from pathlib import Path

from source import PKG, parse

API = PKG / "api"
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
NOTICE = "changed"  # `svc.changed(ledger)`
# Writers that are not Ledger methods: a helper a route calls that appends to the ledger.
HELPERS = {"decide_matrix", "switch_due"}
# Routes that write and do not tell the card runner today. `route name` -> why.
WHY = "does not notify today (owner kept this, 2026-12-09)"
NOT_NOTIFYING = {
    "decide": WHY,  # matrix decision
    "answer_suggestion": WHY,  # Overview change
    "put_layout": "an Overview layout change reaches no card's answer",  # the page's layout save
}


def _self_calls(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    return {n.func.attr for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and isinstance(n.func.value, ast.Name) and n.func.value.id == "self"}


def writing_methods() -> set[str]:
    """The public methods of `Ledger` that reach `_append`."""
    cls = next(n for n in parse(PKG / "ledger" / "service.py").body if isinstance(n, ast.ClassDef) and n.name == "Ledger")
    calls = {m.name: _self_calls(m) for m in cls.body if isinstance(m, FUNCTIONS)}
    writes = {name for name, c in calls.items() if "_append" in c}
    while True:
        more = {name for name, c in calls.items() if c & writes} - writes
        if not more:
            return {n for n in writes if not n.startswith("_")}
        writes |= more


def _is_route(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and isinstance(d.func.value, ast.Name)
               and d.func.value.id == "router" for d in fn.decorator_list)


def _mentions(fn: ast.FunctionDef | ast.AsyncFunctionDef, methods: set[str]) -> list[str]:
    """The writers the function names: `ledger.<writer>(...)`, `ledger.<writer>` handed to a thread, or a helper called or handed to a thread."""
    found = []
    for n in ast.walk(fn):
        if isinstance(n, ast.Attribute) and n.attr in methods and isinstance(n.value, ast.Name) and n.value.id == "ledger":
            found.append(n.attr)
        elif isinstance(n, ast.Name) and n.id in HELPERS:  # called, or handed to `asyncio.to_thread`
            found.append(n.id)
    return found


def _tells(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == NOTICE for n in ast.walk(fn))


def routes() -> list[tuple[Path, ast.FunctionDef | ast.AsyncFunctionDef]]:
    return [(p, n) for p in sorted(API.glob("*.py")) for n in ast.walk(parse(p)) if isinstance(n, FUNCTIONS) and _is_route(n)]


def test_the_writing_methods_are_read_from_the_ledger() -> None:
    assert {"edit_fact", "add", "undo", "resolve", "reopen", "reject_relation"} <= writing_methods()
    assert "state" not in writing_methods()


def test_a_route_that_writes_tells_the_card_runner() -> None:
    writers = writing_methods()
    missing = [f"{p.name}:{fn.name} writes ({', '.join(sorted(set(w)))}) and does not call svc.changed(ledger)"
               for p, fn in routes() if (w := _mentions(fn, writers)) and not _tells(fn) and fn.name not in NOT_NOTIFYING]
    assert not missing, "\n".join(missing)


def test_the_routes_named_as_not_notifying_still_write_and_still_do_not_tell() -> None:
    writers = writing_methods()
    by_name = {fn.name: fn for _, fn in routes()}
    stale = [name for name in NOT_NOTIFYING if name not in by_name or not _mentions(by_name[name], writers) or _tells(by_name[name])]
    assert not stale, f"drop from NOT_NOTIFYING: {stale}"
