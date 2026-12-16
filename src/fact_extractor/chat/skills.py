"""The chat's skills: how to work in one area, kept out of the always-sent prompt and loaded when the model asks (`use_skill`).

A skill is a markdown file in `skills/` named for the skill: a header between two `---` lines with `name` (the file's name without
`.md`) and `when` (one line saying when to load it), then the body, the how-to. The files are read once, when this module is
imported, and a bad one fails the import: names must be lower-case words joined by hyphens and the file's own, `when` and the
body must not be empty, and there must be at least one skill. The system prompt lists each as `name: when` (`skill_list`); the
list changes only when a file does, so the prompt stays static and cached.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from importlib import resources

_NAME = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")
_FIELDS = ("name", "when")


class SkillFileError(ValueError):
    """A skill file is not in the form described in the module docstring."""


@dataclass(frozen=True)
class Skill:
    name: str
    when: str
    body: str


def parse_skill(file: str, raw: str) -> Skill:
    """The skill in a file called `file` (such as `company-rules.md`) holding `raw`, or a `SkillFileError` saying what is wrong."""
    head, found, body = raw.removeprefix("---\n").partition("\n---\n") if raw.startswith("---\n") else ("", "", "")
    if not found:
        raise SkillFileError(f"skills/{file}: must start with a header between two --- lines")
    header: dict[str, str] = {}
    for line in head.splitlines():
        key, colon, value = line.partition(":")
        if not colon or key.strip() not in _FIELDS or key.strip() in header:
            raise SkillFileError(f"skills/{file}: header line {line!r} is not one `name:` or `when:` line, once each")
        header[key.strip()] = value.strip()
    if sorted(header) != sorted(_FIELDS):
        raise SkillFileError(f"skills/{file}: the header needs {' and '.join(_FIELDS)}")
    name, when, body = header["name"], header["when"], body.strip()
    if name != file.removesuffix(".md"):
        raise SkillFileError(f"skills/{file}: name is {name!r}, but must be the file's name, {file.removesuffix('.md')!r}")
    if not _NAME.fullmatch(name):
        raise SkillFileError(f"skills/{file}: name {name!r} must be lower-case words joined by hyphens")
    if not when:
        raise SkillFileError(f"skills/{file}: when is empty")
    if not body:
        raise SkillFileError(f"skills/{file}: the body is empty")
    return Skill(name, when, body)


def parse_skills(files: Sequence[tuple[str, str]]) -> dict[str, Skill]:
    """The skills of these (file name, text) pairs, by name; a bad file, a name used twice or no file at all is a `SkillFileError`."""
    found: dict[str, Skill] = {}
    for file, raw in files:
        skill = parse_skill(file, raw)
        if skill.name in found:
            raise SkillFileError(f"skills/{file}: the skill {skill.name!r} is given twice")
        found[skill.name] = skill
    if not found:
        raise SkillFileError("skills/: no skill files")
    return found


def _read() -> dict[str, Skill]:
    folder = resources.files("fact_extractor.chat").joinpath("skills")
    return parse_skills([(f.name, f.read_text(encoding="utf-8")) for f in sorted(folder.iterdir(), key=lambda f: f.name) if f.name.endswith(".md")])


SKILLS: dict[str, Skill] = _read()


def skill_list(skills: dict[str, Skill] | None = None) -> str:
    """One line for each skill, `name: when`, for the system prompt."""
    return "\n".join(f"{s.name}: {s.when}" for s in (skills or SKILLS).values())
