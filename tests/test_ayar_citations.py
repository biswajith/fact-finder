"""Ayar (the diagnostic skill in `.claude/skills/ayar/`) points a developer at code and at DECISIONS entries.

A pointer that has drifted misleads, so every one is checked here:

- a code citation is written `` `path:line` `text` `` (or `path:first-last`): `text` must be on those lines of `path`;
- `D 7.3` must be entry 3 of section 7 of `docs/DECISIONS.md`;
- every expected behaviour (E1 to E40) names a source, and every tree and test ticket the skill's router names exists.

When a citation fails, read the code again before fixing the number: the behaviour may have changed with it.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".claude" / "skills" / "ayar"
CHECKED = ("SKILL.md", "TICKETS.md", "EXPECTED.md")
TICKETS = tuple(f"K{n:02d}" for n in range(1, 13))
MAX_SPAN = 15  # lines a cited range may cover

# `src/fact_extractor/bid/manifest.py:103-105` `def done`
CITATION = re.compile(r"`(?P<path>[\w./-]+\.[a-z]+):(?P<first>\d+)(?:-(?P<last>\d+))?`(?:\s+`(?P<text>[^`]+)`)?")
DECISION = re.compile(r"\bD (\d+)\.(\d+)\b")
SECTION = re.compile(r"^## (\d+)\. ")
ENTRY = re.compile(r"^(\d+)\. ")


def _read(name: str) -> str:
    return (SKILL / name).read_text(encoding="utf-8")


def _citations() -> list[tuple[str, str, int, int, str | None]]:
    out = []
    for name in CHECKED:
        for m in CITATION.finditer(_read(name)):
            first = int(m["first"])
            out.append((name, m["path"], first, int(m["last"] or first), m["text"]))
    return out


def _decisions() -> dict[int, set[int]]:
    """The entries of each numbered section of DECISIONS.md: a top-level `N. ` line under a `## S. ` heading."""
    entries: dict[int, set[int]] = {}
    section = None
    for line in (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            found = SECTION.match(line)
            section = int(found[1]) if found else None
        elif section is not None and (entry := ENTRY.match(line)):
            entries.setdefault(section, set()).add(int(entry[1]))
    return entries


def test_the_skill_cites_code() -> None:
    assert len(_citations()) > 40  # the pattern still finds them


@pytest.mark.parametrize("name,path,first,last,text", _citations(), ids=lambda v: str(v) if isinstance(v, (str, int)) else "-")
def test_a_code_citation_points_at_its_text(name: str, path: str, first: int, last: int, text: str | None) -> None:
    assert text, f"{name}: `{path}:{first}` has no text after it to check"
    file = ROOT / path
    assert file.is_file(), f"{name}: {path} does not exist (write the path from the repository root)"
    lines = file.read_text(encoding="utf-8").splitlines()
    assert first <= last <= len(lines), f"{name}: {path} has {len(lines)} lines, cited {first}-{last}"
    cited = "\n".join(lines[first - 1:last])
    assert text in cited, f"{name}: {path}:{first}-{last} no longer holds {text!r}"
    assert last - first < MAX_SPAN, f"{name}: {path}:{first}-{last} is too wide to pin anything down"


@pytest.mark.parametrize("name", CHECKED)
def test_a_decision_cited_exists(name: str) -> None:
    entries = _decisions()
    missing = sorted({f"D {s}.{e}" for s, e in DECISION.findall(_read(name)) if int(e) not in entries.get(int(s), set())})
    assert not missing, f"{name} cites entries docs/DECISIONS.md does not have: {', '.join(missing)}"


def test_every_expected_behaviour_names_a_source() -> None:
    rows = {m[1]: m[0] for m in re.finditer(r"^\| (E\d+) \|.*$", _read("EXPECTED.md"), re.M)}
    assert list(rows) == [f"E{n}" for n in range(1, 41)]
    for key, row in rows.items():
        assert DECISION.search(row) or CITATION.search(row), f"{key} has no DECISIONS entry and no code citation"


def test_every_expected_behaviour_a_tree_names_exists() -> None:
    known = set(re.findall(r"^\| (E\d+) \|", _read("EXPECTED.md"), re.M))
    for name in ("SKILL.md", "TICKETS.md"):
        assert set(re.findall(r"\bE\d+\b", _read(name))) <= known, name


def test_the_router_and_the_trees_agree() -> None:
    trees = re.findall(r"^## (T\d+) ", _read("TICKETS.md"), re.M)
    assert trees == [f"T{n}" for n in range(1, 13)]
    assert set(re.findall(r"\| (T\d+) \|", _read("SKILL.md"))) == set(trees)


@pytest.mark.parametrize("ticket", TICKETS)
def test_a_test_ticket_is_complete(ticket: str) -> None:
    folder = SKILL / "tickets" / ticket
    for part in ("ticket.md", "setup.sh", "expected.md"):
        assert (folder / part).is_file(), f"{ticket} lacks {part}"
    assert "**Verdict: " in (folder / "expected.md").read_text(encoding="utf-8")
    assert "Verdict" not in (folder / "ticket.md").read_text(encoding="utf-8"), "the ticket must not give its verdict away"
