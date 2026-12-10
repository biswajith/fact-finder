"""Files, safely: atomic writes, JSON lines, and path joins that cannot leave their folder."""

from __future__ import annotations

import fcntl
import json
import os
import re
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from ..domain.types import Json


class UnsafePath(ValueError):
    """A name or path that would leave the folder it belongs in. The API layer answers it with a 404."""


class DamagedFile(ValueError):
    """A stored JSON or JSON-lines file that cannot be read. The API answers 500 naming the file; `read_json_or` still
    treats it as missing."""

    def __init__(self, path: Path, why: str) -> None:
        super().__init__(f"{path.name} is damaged: {why}")
        self.path = path
        self.why = why


_SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_UNSAFE_CHARS = re.compile(r"[^A-Za-z0-9._-]")


def check_name(name: str) -> str:
    """`name` itself when it is one plain path component (letters, digits, `.`, `_`, `-`), else UnsafePath."""
    if not _SAFE_NAME.match(name) or name.strip(".") == "" or ".." in name:
        raise UnsafePath(f"{name!r} is not a plain name")
    return name


def safe_name(name: str) -> str:
    """A folder name made from any text: every other character becomes `_`. Not injective: callers that need
    the true name keep it elsewhere (the results index does)."""
    out = _UNSAFE_CHARS.sub("_", name)
    return out if out.strip(".") else "_"


def safe_join(root: Path, *parts: str) -> Path:
    """`root` joined with `parts`, which must stay inside `root` once symlinks are resolved."""
    base = root.resolve()
    path = (base.joinpath(*parts)).resolve()
    if path != base and base not in path.parents:
        raise UnsafePath(f"{'/'.join(parts)!r} leaves {root}")
    return path


def atomic_write(path: Path, data: str | bytes) -> None:
    """Write the whole file or none of it: a temp file beside it, flushed, then renamed over it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = data.encode("utf-8") if isinstance(data, str) else data
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def dumps(value: Json, *, indent: int | None = 2) -> str:
    return json.dumps(value, indent=indent, ensure_ascii=False) + "\n"


def write_json(path: Path, value: Json, *, indent: int | None = 2) -> None:
    atomic_write(path, dumps(value, indent=indent))


@contextmanager
def locked(path: Path) -> Iterator[None]:
    """Hold an exclusive lock on `path` (created with its folder when missing) for the block: between the threads of
    this process and between processes (the server and a CLI run share a runs folder). POSIX `flock`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def read_json(path: Path) -> Json:
    """The JSON in the file. A missing file raises FileNotFoundError, a damaged one DamagedFile."""
    try:
        value: Json = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:  # JSONDecodeError, UnicodeDecodeError
        raise DamagedFile(path, str(e)) from e
    return value


def read_json_or(path: Path, default: Json) -> Json:
    """The JSON in the file, or `default` when it is missing or damaged."""
    try:
        return read_json(path)
    except (OSError, ValueError):
        return default


def append_jsonl(path: Path, *values: Json) -> None:
    """Add lines to a JSON-lines file (created with its folder when missing): all of them in one write, flushed to
    disk once, so the lines of one operation land together. When the file ends with a line cut short (the process
    died while appending), the new lines start on a line of their own; the cut line stays damaged, and is skipped and
    reported by its readers, instead of taking the first new line with it."""
    if not values:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    data = "".join(json.dumps(v, ensure_ascii=False) + "\n" for v in values).encode("utf-8")
    with path.open("ab+") as f:
        f.seek(0, os.SEEK_END)
        if f.tell() > 0:
            f.seek(-1, os.SEEK_END)
            if f.read(1) != b"\n":
                data = b"\n" + data
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def scan_jsonl(path: Path) -> tuple[list[Json], list[int]]:
    """The values of a JSON-lines file and the numbers of its damaged lines, skipped. A last line cut short (the
    process died while appending) is dropped and not counted. A missing file has neither."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return [], []
    out: list[Json] = []
    damaged: list[int] = []
    for n, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            value: Json = json.loads(line)
        except ValueError:
            if n != len(lines):
                damaged.append(n)
            continue
        out.append(value)
    return out, damaged


def read_jsonl(path: Path, *, strict: bool = True) -> list[Json]:
    """The lines of a JSON-lines file; none for a missing file. A last line that is cut short (the process died
    while appending) is dropped; a damaged line anywhere else raises DamagedFile naming its number, unless `strict` is
    off: then every damaged line is skipped (the correction log must stay readable, whatever happened to a line)."""
    values, damaged = scan_jsonl(path)
    if strict and damaged:
        raise DamagedFile(path, f"line {damaged[0]} is not JSON") from None
    return values
