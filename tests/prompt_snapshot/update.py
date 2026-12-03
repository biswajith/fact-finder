"""Write the prompt snapshot: `OPENAI_API_KEY= uv run --offline python tests/prompt_snapshot/update.py`.

Each entry of `build()` goes to `tests/fixtures/prompts/<area>/<name>.txt`, byte for byte; files for entries that no
longer exist are deleted. Run it only when a prompt changed on purpose, and read the diff before committing it.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from prompt_snapshot.build import build  # noqa: E402

ROOT = HERE.parent / "fixtures" / "prompts"


def path_of(name: str) -> Path:
    return ROOT / f"{name}.txt"


def stored() -> dict[str, str]:
    return {str(p.relative_to(ROOT))[:-4]: p.read_bytes().decode("utf-8") for p in sorted(ROOT.rglob("*.txt"))}


def main() -> None:
    built = build()
    for name in set(stored()) - set(built):
        path_of(name).unlink()
    for name, text in built.items():
        path_of(name).parent.mkdir(parents=True, exist_ok=True)
        path_of(name).write_bytes(text.encode("utf-8"))
    print(f"{len(built)} prompts written to {ROOT}")


if __name__ == "__main__":
    main()
