# Cross-cutting: one job per function

Rule: a function does one thing. If you need "and" to describe it ("parse the
answer **and** retry **and** log"), it gets split. The audit found `create_app`
at 870 lines (every route nested inside it), `agent.chat` at 231 lines (routing,
approval, lookups, the tool loop, compose and persistence in one body),
`units.extract` at 156 lines, and `cli.main` at 144 lines.

This is not a separate phase. It applies from phase 1 onward, a check enforces it,
and a last pass deals with what remains.

## The check (lands in phase 1)

`tests/architecture/test_function_shape.py` uses an AST scan over `src/`. Its
limits apply to new packages as soon as they exist:

| Limit | Value | Why |
| --- | --- | --- |
| Body length | ≤ 60 lines (docstring excluded) | Fits on one screen |
| Branches (`if`/`for`/`while`/`try`/`match` case/boolean op) | ≤ 10 | A function with more branches is several decisions in one place |
| Nesting depth | ≤ 4 | Deep nesting hides a second job |
| Nested `def` inside a function | ≤ 10 lines each | Prevents `create_app`-style closures that hold the whole app |
| Parameters | ≤ 7 (keyword-only beyond 3) | Long parameter lists mean the function serves several callers' jobs |

- **Exceptions** go in `tests/architecture/allowlist.py`, as
  `(path, function, limit, reason)`. A real reason is required. For example, a
  prompt-building function that is long only because of literal text can be
  allowed. The allowlist must shrink over time: an entry whose function now passes
  fails the test, so it gets removed.
- **Prompt text** lives in module-level constants or in the playbook `.md`
  files, not inside function bodies, so it does not count toward a function's
  length.

## Frontend (lands in phase 6)

- ESLint enforces `max-lines-per-function: 80`, `complexity: 10` and
  `max-depth: 4`.
- A component over 200 lines is split.
- Hooks return at most about 10 fields. `bidFlow`'s 45 is the opposite example.

## Per phase

Each phase's gate includes `test_function_shape.py` for the packages it adds. The
known offenders get their own split as the phase that replaces them lands:

| Old function | Lines | Split in phase | Into |
| --- | --- | --- | --- |
| `web/server.py` `create_app` | 870 | 5 | one router module per area, a 20-line factory |
| `web/agent.py` `chat` | 231 | 4 | `chat/turn.py` stages: judge pending plan, look, propose, wait/act, compose, store |
| `units.py` `extract` | 156 | 2 | `extract/pipeline.py` round builders + `calls.Executor` |
| `cli.py` `main` / `_bid` / `_compare` | 144 / 116 / 104 | 5 | one function per subcommand, a parser table |
| `ladder.py` `apply` | 124 | 3 | one function per relation kind |
| `web/workspace.py` `replay` | ~80 | 3 | one handler per ledger op |
| `units.py` `_Run.call` | ~90 | 2 | `Executor`: send, check coverage, re-ask, record |

## Final pass (after phase 6, before the merge)

1. Run the check with the allowlist emptied. List every failure.
2. Split each failing function where the split names a real job. Keep an allowlist
   entry, with its reason, where splitting would only scatter one job, such as a
   literal table or a straight-line prompt assembly.
3. **goldset** (`build_graph` 357 lines, `verify` 118) is a copied package. It is
   refactored in this pass, in separate commits, with its own tests
   (`tests/goldset_builder/`) as the gate. The repo is the reference copy now
   (GOAL.md), so drift from the sibling repo is accepted.
4. **Independent test audit.** A reviewer who did not port the tests compares each deleted old test file with its replacement, one behavioural assertion at a time. Phase 3 ported 713 assertions as 700, two of the ported suites were never read line by line, and the new end-to-end tests stand in for most of the gap. List every assertion that was dropped without a replacement, then restore it or justify it.
5. **Shrink.** After phase 5, `src/fact_extractor` has 15.0k code lines (non-blank, non-comment), against 12.7k on `main` before the rewrite, even though features were removed. `bid/` alone has 3.6k against about 2.4k in the old modules. Find duplication, wrappers that only forward, dataclasses that mirror each other, and tests of glue. The target is at or below main's count, with the gates unchanged. Report per package, before and after.
6. Also look for split-worthy functions under the limits: one that mixes IO with
   logic, or a model call with parsing. Use judgement here; there is no metric.

## Final pass: result (2026-11-26)

- **Allowlist:** empty. `src/goldset` is under the same shape check, mypy strict and its own layer rules.
- **goldset:** `build_graph` split into one module per stage. Output unchanged (records, plans, report, cache keys).
- **Test audit:** `docs/rewrite/test-audit.md`. 853 assertion groups; the 42 gap entries are restored (32),
  fixed and restored (1), or justified (9). The precedence editor, lost in the UI rebuild, is back.
- **IO/logic splits:** `classify.by_model` → `parse_classification`, `speakers.by_model` → `parse_sides`,
  `settings.read_dotenv` → `parse_dotenv`.
- **Shrink: target not met.** 15,184 code lines against main's 12,871 (13,316 without docstrings). Measured in code
  tokens (comments and docstrings excluded) the rewrite is 148.9k against main's 128.1k, so the growth is not
  formatting. It is spread over every module (about 15 to 25% per module against its old counterpart), which matches what the rules
  cost: strict types and typed Wire/tool-arg models instead of dicts, one router per area, and functions small enough
  to pass the shape check, each with a signature and a docstring. Dead-code and duplicate-code scans found little
  (one duplicated helper, two dead functions, 11 unused imports). Getting under main's count would mean loosening
  those rules or removing features, so the target is dropped, with these numbers as the reason.
