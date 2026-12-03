"""The first words of a run of texts, one text per line."""

from __future__ import annotations

from collections.abc import Iterable


def first_words(texts: Iterable[str], words: int | None = None, *, labels: Iterable[str] | None = None) -> str:
    """The first `words` words of `texts` (None: all of them), one text per line; a blank text is skipped.
    `labels`, one per text, is written in front of each text's (truncated) words; a skipped text drops its label."""
    out: list[str] = []
    left = words
    label_it = iter(labels) if labels is not None else None
    for text in texts:
        label = next(label_it, "") if label_it is not None else ""
        parts = text.split()
        if not parts:
            continue
        if left is None:
            out.append(label + " ".join(parts))
            continue
        out.append(label + " ".join(parts[:left]))
        left -= len(parts)
        if left <= 0:
            break
    return "\n".join(out)
