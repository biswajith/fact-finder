"""The run report (report.md): counts, coverage, the problems found most often, the items a human must look at."""

import json
import re
from collections import Counter

from .coverage import CoverageReport, render_units
from .deps import Round
from .schemas import Item


def _problems(items: dict[str, Item]) -> Counter[str]:
    """How often each kind of problem came up, over every attempt."""
    problems: Counter[str] = Counter()
    for i in items.values():
        for a in i.history:
            problems.update(re.sub(r"^evidence \d+: ", "", e).split(":")[0].split(" (")[0] for e in a.check_errors)
            if a.gate is not None:
                problems.update("gate " + f.split(":")[0] for f in a.gate.failing)
    return problems


def _summary(items: dict[str, Item], rounds: int) -> list[str]:
    status = Counter(i.status for i in items.values())
    accepted = [i for i in items.values() if i.status == "accepted"]
    first_pass = sum(1 for i in accepted if i.attempts == 1 and i.history[-1].verdict is None)
    return [
        "# Golden dataset run report", "",
        f"Rounds: {rounds}. Items: {len(items)}. " + ", ".join(f"{k}: {v}" for k, v in sorted(status.items())) + ".",
        f"Accepted: {len(accepted)} ({first_pass} on the first try, {len(accepted) - first_pass} after self-correction).", "",
    ]


def _task_table(rd: Round, coverage: dict[str, CoverageReport]) -> list[str]:
    lines = ["| Task | Mode | Chunks | Accepted (min) | Coverage | Dropped | Needs human |", "|---|---|---|---|---|---|---|"]
    for t in rd.tasks.values():
        c = Counter(i.status for i in rd.mine(t))
        cov = coverage[t.id]
        lines.append(f"| {t.id} | {t.mode} | {len(rd.deps.atlas[t.source_id].chunks)} | {c['accepted']} ({rd.deps.target(t)}) | "
                     f"{cov.covered}/{cov.total} ({cov.ratio:.0%}) | {c['dropped']} | {c['needs_human']} |")
    return lines


def _coverage_section(rd: Round, coverage: dict[str, CoverageReport]) -> list[str]:
    lines = ["", f"## Coverage (target {rd.deps.cfg.coverage.target:.0%})", ""]
    for t in rd.tasks.values():
        cov = coverage[t.id]
        kinds = ", ".join(f"{k} {a}/{b}" for k, (a, b) in sorted(cov.by_kind.items()))
        lines += [f"`{t.id}`: {kinds}", ""]
        if cov.uncovered:
            lines += ["Not covered, rarest first:", render_units(cov.uncovered, 15), ""]
    return lines


def report(rd: Round, coverage: dict[str, CoverageReport]) -> str:
    items = rd.items
    lines = _summary(items, rd.rnd) + _task_table(rd, coverage) + _coverage_section(rd, coverage)
    lines += ["## Most common problems found (all attempts)", ""]
    lines += [f"- {k}: {v}" for k, v in _problems(items).most_common(12)] or ["- none"]
    lines += ["", "## Needs human", ""]
    lines += [f"- {i.id} ({i.task_id}): {i.note}" for i in items.values() if i.status == "needs_human"] or ["- none"]
    lines += ["", "## Model usage", "", "```json", json.dumps(rd.deps.brain.ledger.as_dict(), indent=2), "```", ""]
    return "\n".join(lines)
