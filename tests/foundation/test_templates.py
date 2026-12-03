"""The prompt-file loader (text/templates.py) and the rules every prompt file keeps."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from fact_extractor.text.templates import PromptFileError, fill, load, load_sections

SRC = Path(__file__).resolve().parents[2] / "src" / "fact_extractor"


@pytest.fixture
def pkg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """A throwaway package `tplpkg` with a `prompts/` folder."""
    (tmp_path / "tplpkg" / "prompts").mkdir(parents=True)
    (tmp_path / "tplpkg" / "__init__.py").write_text("")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.delitem(sys.modules, "tplpkg", raising=False)  # each test has its own folder
    return "tplpkg"


def write(tmp_path: Path, name: str, text: str) -> None:
    (tmp_path / "tplpkg" / "prompts" / name).write_text(text, encoding="utf-8", newline="")


def test_load_gives_the_file_without_its_final_newline(pkg: str, tmp_path: Path) -> None:
    write(tmp_path, "a.md", "one {x}\ntwo\n")
    assert load(pkg, "prompts/a.md", slots=("x",)) == "one {x}\ntwo"


def test_json_braces_are_not_slots(pkg: str, tmp_path: Path) -> None:
    write(tmp_path, "a.md", 'Answer {"steps": [1], "A": {"b": 2}} for {who}.\n')
    assert load(pkg, "prompts/a.md", slots=("who",)).startswith('Answer {"steps"')


def test_slots_must_match_the_ones_named(pkg: str, tmp_path: Path) -> None:
    write(tmp_path, "a.md", "{a} and {b}\n")
    with pytest.raises(PromptFileError, match="slots"):
        load(pkg, "prompts/a.md", slots=("a",))
    with pytest.raises(PromptFileError, match="slots"):
        load(pkg, "prompts/a.md", slots=("a", "b", "c"))


@pytest.mark.parametrize("text", ["no newline", "two newlines\n\n", ""])
def test_a_file_ends_with_exactly_one_newline(pkg: str, tmp_path: Path, text: str) -> None:
    write(tmp_path, "a.md", text)
    with pytest.raises(PromptFileError, match="one newline"):
        load(pkg, "prompts/a.md")


def test_a_missing_file_names_itself(pkg: str) -> None:
    with pytest.raises(PromptFileError, match="no such prompt file"):
        load(pkg, "prompts/none.md")


def test_fill_replaces_every_slot_each_value_once() -> None:
    assert fill("{a}-{b}-{a}", a="1", b="2") == "1-2-1"


def test_fill_leaves_braces_and_backslashes_in_a_value_alone() -> None:
    got = fill("x {body} y {other}", body="{other} \\1 \\g<0> {body}", other="O")
    assert got == "x {other} \\1 \\g<0> {body} y O"


def test_fill_needs_a_value_for_every_slot_and_a_slot_for_every_value() -> None:
    with pytest.raises(PromptFileError):
        fill("{a} {b}", a="1")
    with pytest.raises(PromptFileError):
        fill("{a}", a="1", b="2")


def test_fill_takes_text_only() -> None:
    values: dict[str, object] = {"n": 3}
    with pytest.raises(TypeError, match="text"):
        fill("{n}", **values)


def test_sections_come_in_the_order_the_code_names(pkg: str, tmp_path: Path) -> None:
    write(tmp_path, "s.md", "## B\nsecond {x}\nmore\n\nand a blank line in it\n\n## A\nfirst\n")
    got = load_sections(pkg, "prompts/s.md", names=("A", "B"), slots={"B": ("x",)})
    assert list(got) == ["A", "B"]
    assert got == {"A": "first", "B": "second {x}\nmore\n\nand a blank line in it"}


@pytest.mark.parametrize("text, names, match", [
    ("## A\none\n\n## B\ntwo\n", ("A",), "entries"),
    ("## A\none\n", ("A", "B"), "entries"),
    ("## A\none\n\n## A\ntwo\n", ("A",), "given twice"),
    ("## A\none\n## B\ntwo\n", ("A", "B"), "followed by one blank line"),
    ("text\n## A\none\n", ("A",), "text before the first"),
])
def test_section_errors(pkg: str, tmp_path: Path, text: str, names: tuple[str, ...], match: str) -> None:
    write(tmp_path, "s.md", text)
    with pytest.raises(PromptFileError, match=match):
        load_sections(pkg, "prompts/s.md", names=names)


def test_a_repeated_name_in_the_code_is_refused(pkg: str, tmp_path: Path) -> None:
    write(tmp_path, "s.md", "## A\none\n")
    with pytest.raises(PromptFileError):
        load_sections(pkg, "prompts/s.md", names=("A", "A"))


def test_section_slots_are_checked_per_entry(pkg: str, tmp_path: Path) -> None:
    write(tmp_path, "s.md", "## A\n{x}\n\n## B\nplain\n")
    with pytest.raises(PromptFileError, match="## A"):
        load_sections(pkg, "prompts/s.md", names=("A", "B"))


# --- the files themselves ---------------------------------------------------------------------


def prompt_files() -> list[Path]:
    return sorted(p for folder in [*SRC.rglob("prompts"), *SRC.rglob("shared")] if folder.is_dir()
                  for p in folder.rglob("*.md"))


def test_there_are_prompt_files() -> None:
    assert len(prompt_files()) >= 20


@pytest.mark.parametrize("path", prompt_files(), ids=lambda p: str(p.relative_to(SRC)))
def test_a_prompt_file_is_clean(path: Path) -> None:
    raw = path.read_bytes()
    assert b"\r" not in raw, "LF only"
    assert raw.endswith(b"\n") and not raw.endswith(b"\n\n"), "exactly one final newline"
    text = raw.decode("utf-8")
    assert not [n for n, ln in enumerate(text.split("\n"), 1) if ln != ln.rstrip()], "no trailing spaces"


def test_every_prompt_file_is_read_by_a_module() -> None:
    code = "\n".join(p.read_text(encoding="utf-8") for p in SRC.rglob("*.py"))
    orphans = [str(p.relative_to(SRC)) for p in prompt_files() if f"/{p.name}\"" not in code]
    assert not orphans, f"no module loads {orphans}"
