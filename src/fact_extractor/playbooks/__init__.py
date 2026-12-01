"""Playbooks: the standing rules for reading one kind of document.

A playbook is a markdown file `<name>.md`: a header between `---` lines that code reads
(the authority, the allowed codes and flags, which calls run, the allowed relation kinds, votes,
level, visibility, summary sections, version), then a body that the model reads. The header
is `key: value`, lists are `[a, b]`, `#` starts a comment, and an indented line continues the
value above it. There is no YAML dependency.

A body is one of two things. The `rfp` and `reissued-rfp` bodies are the whole system prompt,
with `{categories}`, `{precedence}` and `{flag_tests}` standing where code inserts the
category definitions, the order and the flag tests. Every other body holds only the reading
rules; `system()` puts the opening, the reader and the input paragraph before it and the
categories and flags after it. The header key `reads` names what is being read.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from importlib import resources

from .definitions import EXTRA_DEFINITIONS as DEFINITIONS
from .definitions import FLAG_TESTS, definition

AUTHORITIES = ("buyer", "speaker", "notes")
ROLES = ("base", "change", "context")
CALLS = ("LABEL", "STATE", "CHECK", "XREF", "RELATE")
RELATIONS = ("REPLACES", "REMOVES", "ADDS", "CLARIFIES", "CONFIRMS", "DISAGREES", "NONE")
VISIBILITIES = ("external", "internal")
RELATE_TO = ("", "earlier documents")

_KEYS = {
    "name", "description", "reads", "version", "authority", "role", "codes", "flags", "precedence",
    "calls", "relations", "relate_to", "votes", "level", "visibility", "sections",
}
_LISTS = {"codes", "flags", "precedence", "calls", "relations", "sections"}
_INTS = {"version", "votes"}
_REQUIRED = ("name", "description", "authority", "role", "codes", "calls")
_RFP_WORDING = ("rfp", "reissued-rfp")  # the two playbooks that keep the exact RFP wording


@dataclass(frozen=True)
class Playbook:
    name: str
    description: str
    version: int
    authority: str
    role: str
    codes: tuple[str, ...]
    flags: tuple[str, ...]
    precedence: tuple[str, ...]
    calls: tuple[str, ...]
    relations: tuple[str, ...]
    relate_to: str
    votes: int
    level: str
    visibility: str
    sections: tuple[str, ...]
    body: str
    reads: str = ""

    @property
    def key(self) -> str:
        return f"{self.name}@{self.version}"

    @property
    def spoken(self) -> bool:
        """Whether the document records people speaking, so each unit has a speaker (a call)."""
        return self.authority == "speaker"

    @property
    def noun(self) -> str:
        """How the task texts name the document: the RFP wording is kept byte for byte."""
        return "the RFP" if self.name in _RFP_WORDING else "the document"

    def system(self) -> str:
        """The system prompt of the label round."""
        categories = "\n".join(definition(c) for c in self.codes)
        flag_tests = "\n".join("- " + FLAG_TESTS[f] for f in self.flags)
        if "{categories}" in self.body:
            return (
                self.body.replace("{categories}", categories)
                .replace("{precedence}", ", ".join(self.precedence))
                .replace("{flag_tests}", flag_tests)
            )
        return f"""You read {self.reads} for a bid manager, unit by unit.

THE READER
The bid manager uses your work at three moments:
- Deciding whether to bid: can we qualify, can we win, what will it cost, what risk do we take on.
- Writing and submitting the proposal: what it must contain and answer, in what form, by when, and how it is scored.
- After winning: what the contract obliges the winner to do.
The bid manager reads your work instead of the source, and must not miss a deadline, a mandatory item, or a risky contract term.

INPUT
The user sends {self.reads} as tagged text. Each line is one unit and starts with its ID in brackets, for example [p12.4]. A second message gives your task and its output format. Write nothing but that output.

{self.body}

CATEGORIES
{categories}
When a point fits more than one code, use the first that fits in this order: {", ".join(self.precedence)}.

FLAGS
{flag_tests}

Judge every unit by the same standard, whatever the units around it got."""


@dataclass(frozen=True)
class _Header:
    """The header of a playbook file, each value in the form its key calls for."""

    text: dict[str, str]
    lists: dict[str, tuple[str, ...]]
    ints: dict[str, int]


def _list(raw: str, key: str, where: str) -> tuple[str, ...]:
    if not (raw.startswith("[") and raw.endswith("]")):
        raise ValueError(f"{where}: {key} must be a list like [a, b]")
    return tuple(x.strip() for x in raw[1:-1].split(",") if x.strip())


def _int(raw: str, key: str, where: str) -> int:
    try:
        return int(raw)
    except ValueError:
        raise ValueError(f"{where}: {key} must be a whole number, not {raw!r}") from None


def _add_header_line(raw: dict[str, str], last: str, ln: str, *, where: str) -> str:
    """Add one header line to `raw`; returns the key the next continuation line belongs to."""
    if ln[0] in " \t":
        if not last:
            raise ValueError(f"{where}: a continuation line with no key above it")
        raw[last] += " " + ln.strip()
        return last
    key, sep, rest = ln.partition(":")
    key = key.strip()
    if not sep or key not in _KEYS:
        raise ValueError(f"{where}: unknown header key {key!r}")
    if key in raw:
        raise ValueError(f"{where}: header key {key!r} given twice")
    raw[key] = rest.strip()
    return key


def _raw_header(lines: list[str], where: str) -> tuple[dict[str, str], int]:
    """The `key: value` pairs between the two `---` lines, and the index of the closing line."""
    if not lines or lines[0].strip() != "---":
        raise ValueError(f"{where}: the file must start with a --- header line")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        raise ValueError(f"{where}: the header has no closing --- line") from None
    raw: dict[str, str] = {}
    last = ""
    for ln in lines[1:end]:
        ln = "" if ln.lstrip().startswith("#") else ln.split(" #", 1)[0]
        if ln.strip():
            last = _add_header_line(raw, last, ln, where=where)
    return raw, end


def _header(raw: dict[str, str], where: str) -> _Header:
    for key in _REQUIRED:
        if key not in raw:
            raise ValueError(f"{where}: header key {key!r} is missing")
    header = _Header({}, {}, {})
    for key, value in raw.items():
        value = value.strip()
        if key in _LISTS:
            header.lists[key] = _list(value, key, where)
        elif key in _INTS:
            header.ints[key] = _int(value, key, where)
        else:
            header.text[key] = value
    return header


def _check(key: str, got: tuple[str, ...], allowed: tuple[str, ...], *, where: str) -> None:
    bad = [g for g in got if g not in allowed]
    if bad:
        raise ValueError(f"{where}: unknown {key} {bad[0]!r}; allowed: {', '.join(allowed) or 'none'}")


def _validate(h: _Header, body: str, where: str) -> None:
    _check("authority", (h.text["authority"],), AUTHORITIES, where=where)
    _check("role", (h.text["role"],), ROLES, where=where)
    _check("calls", h.lists["calls"], CALLS, where=where)
    _check("relations", h.lists.get("relations", ()), RELATIONS, where=where)
    _check("relate_to", (h.text.get("relate_to", ""),), RELATE_TO, where=where)
    _check("visibility", (h.text.get("visibility", "external"),), VISIBILITIES, where=where)
    _check("flags", h.lists.get("flags", ()), tuple(FLAG_TESTS), where=where)
    try:
        for c in h.lists["codes"]:
            definition(c)
    except KeyError as e:
        raise ValueError(f"{where}: unknown category code {e.args[0]!r}") from None
    if sorted(h.lists.get("precedence", h.lists["codes"])) != sorted(h.lists["codes"]):
        raise ValueError(f"{where}: precedence must list exactly the codes")
    if "RELATE" in h.lists["calls"] and not h.lists.get("relations"):
        raise ValueError(f"{where}: RELATE needs a relations list")
    if "{categories}" not in body and not h.text.get("reads"):
        raise ValueError(f"{where}: a body without {{categories}} needs a reads: key")


def parse(text: str, where: str = "playbook") -> Playbook:
    """Read one playbook file. Anything the header gets wrong raises ValueError naming `where`."""
    lines = text.split("\n")
    raw, end = _raw_header(lines, where)
    h = _header(raw, where)
    body = "\n".join(lines[end + 1:]).strip("\n")
    _validate(h, body, where)
    codes = h.lists["codes"]
    return Playbook(
        name=h.text["name"], description=h.text["description"], version=h.ints.get("version", 1),
        authority=h.text["authority"], role=h.text["role"], codes=codes, flags=h.lists.get("flags", ()),
        precedence=h.lists.get("precedence", codes), calls=h.lists["calls"], relations=h.lists.get("relations", ()),
        relate_to=h.text.get("relate_to", ""), votes=h.ints.get("votes", 3), level=h.text.get("level", "1"),
        visibility=h.text.get("visibility", "external"), sections=h.lists.get("sections", ()), body=body,
        reads=h.text.get("reads", ""),
    )


def _files() -> dict[str, resources.abc.Traversable]:
    root = resources.files(__name__)
    return {p.name[:-3]: p for p in root.iterdir() if p.name.endswith(".md")}


def names() -> list[str]:
    return sorted(_files())


@lru_cache(maxsize=None)
def load(name: str) -> Playbook:
    files = _files()
    if name not in files:
        raise ValueError(f"no playbook named {name!r}; known: {', '.join(sorted(files))}")
    pb = parse(files[name].read_text(encoding="utf-8"), f"{name}.md")
    if pb.name != name:
        raise ValueError(f"{name}.md: the name in the header is {pb.name!r}")
    return pb


def all() -> list[Playbook]:  # noqa: A001 - the name is the contract
    return [load(n) for n in names()]
