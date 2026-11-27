"""Functions allowed to break a shape limit (test_function_shape.py).

Each entry is `(path under src/fact_extractor (goldset: ../goldset/x.py), qualified function name, limit name): reason`. The reason is
required. An entry whose function now passes fails the test, so the list only shrinks.
Limit names: lines, branches, depth, nested, params.
"""

from __future__ import annotations

ALLOWED: dict[tuple[str, str, str], str] = {
    ("../goldset/runner.py", "run", "params"): (
        "fact_extractor.eval.golden calls run(sources, prompts, out, cfg, ...) with cfg positional and is outside this "
        "pass; make cfg keyword-only there, then drop this entry"
    ),
}
