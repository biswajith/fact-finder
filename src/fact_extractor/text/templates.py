"""Prompt files: the words sent to a model live in markdown files next to the module that sends them.

A file is the prompt byte for byte, plus exactly one final newline. A slot is `{name}` with a lower-case name; the
code that loads a file names its slots, and loading fails unless the file has exactly those. JSON braces such as
`{"steps": ...}` are not slots. `fill` puts values in the slots in one pass, so braces or backslashes inside a value
(a fact, a playbook body) are left as they are.

A file of several short entries has a `## NAME` line before each, and one blank line between entries. The code names
the entries it expects, in its own order: the order of a dict can reach the model, so it never comes from the file.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from importlib import resources

SLOT = re.compile(r"\{([a-z_]+)\}")
_ENTRY = re.compile(r"(?m)^## (\S+)\n")


class PromptFileError(ValueError):
    """A prompt file is missing, or its slots or entries are not the ones the code names."""


def _read(package: str, path: str) -> str:
    try:
        raw = resources.files(package).joinpath(path).read_text(encoding="utf-8")
    except (FileNotFoundError, ModuleNotFoundError) as e:
        raise PromptFileError(f"{package}/{path}: no such prompt file") from e
    if not raw.endswith("\n") or raw.endswith("\n\n"):
        raise PromptFileError(f"{package}/{path}: must end with exactly one newline")
    return raw[:-1]


def slots_of(template: str) -> set[str]:
    """The slot names a text holds."""
    return set(SLOT.findall(template))


def _checked(where: str, template: str, slots: Sequence[str]) -> str:
    found, want = slots_of(template), set(slots)
    if found != want:
        raise PromptFileError(f"{where}: slots {sorted(found)}, the code names {sorted(want)}")
    return template


def load(package: str, path: str, *, slots: Sequence[str] = ()) -> str:
    """The prompt in `package`'s file `path` (relative, such as `prompts/x.md`), with exactly the slots named."""
    return _checked(f"{package}/{path}", _read(package, path), slots)


def _entries(where: str, text: str) -> dict[str, str]:
    parts = _ENTRY.split(text)
    if parts[0]:
        raise PromptFileError(f"{where}: text before the first ## line")
    pairs = list(zip(parts[1::2], parts[2::2], strict=True))
    found: dict[str, str] = {}
    for n, (name, body) in enumerate(pairs):
        if n < len(pairs) - 1:
            if not body.endswith("\n\n"):
                raise PromptFileError(f"{where}: entry {name} must be followed by one blank line")
            body = body[:-2]
        if name in found:
            raise PromptFileError(f"{where}: entry {name} is given twice")
        found[name] = body
    return found


def load_sections(package: str, path: str, *, names: Sequence[str],
                  slots: Mapping[str, Sequence[str]] | None = None) -> dict[str, str]:
    """The entries of a `## NAME` file, in the order of `names`; `slots` names the slots of the entries that have any."""
    where = f"{package}/{path}"
    found = _entries(where, _read(package, path))
    if set(found) != set(names) or len(names) != len(set(names)):
        raise PromptFileError(f"{where}: entries {sorted(found)}, the code names {sorted(names)}")
    named = slots or {}
    return {n: _checked(f"{where} ## {n}", found[n], named.get(n, ())) for n in names}


def fill(template: str, **values: str) -> str:
    """`template` with each slot replaced by its value, in one pass. Every slot needs a value and every value a slot."""
    found = slots_of(template)
    if found != set(values):
        raise PromptFileError(f"slots {sorted(found)}, values given for {sorted(values)}")
    bad = [k for k, v in values.items() if not isinstance(v, str)]
    if bad:
        raise TypeError(f"slot values must be text: {', '.join(bad)}")
    return SLOT.sub(lambda m: values[m.group(1)], template)
