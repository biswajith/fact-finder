"""Reading the change IDs a model cited (C1, C2) in a write-up or table row."""

from __future__ import annotations

import re

CHANGE_ID = re.compile(r"\bC(\d+)\b", re.IGNORECASE)


def change_ids(raw: str) -> list[str]:
    """The IDs of the changes a model cited (C1, c2), in order, each once, written as C<n>."""
    return list(dict.fromkeys(f"C{int(n)}" for n in CHANGE_ID.findall(raw)))
