"""The plain words for a conflict: what each origin means and what choosing an option changes.

The server words them so the Conflicts page, the Values page and the chat all say the same thing. Pure functions of the
stored records; no IO.
"""

from __future__ import annotations

from collections.abc import Mapping

from .types import Json

ORIGIN_MEANING: dict[str, str] = {
    "check": "One document contradicts itself.",
    "xref": "A document points at something that is not there.",
    "relate": "A document changes or contradicts another document.",
    "ladder": "Documents of different levels disagree. Both are kept until you choose.",
    "pair": "Two facts look like the same point but differ.",
    "key": "The buyer gives two values for one thing.",
    "consistency": "A change you made disagrees with another fact.",
    "raised": "Someone raised this in the chat.",
    "team": "A document read after a change of the bid team says otherwise.",
}
ASK_EFFECT = "Changes nothing. The conflict stays open as a question for the buyer."
KEEP_EFFECT = "Closes the conflict. Both facts stay as they are."


def origin_meaning(origin: str) -> str:
    """One line on what a conflict of this origin is."""
    return ORIGIN_MEANING.get(origin, "")


def change_effect(change: Mapping[str, Json]) -> str:
    """One sentence on what a recorded change does."""
    op = str(change.get("op", ""))
    if op == "set_value":
        return f'Sets "{change.get("key", "")}" to "{change.get("value", "")}".'
    if op == "retire":
        return f'Retires the bid team\'s value of "{change.get("key", "")}": it follows the documents again.'
    if op == "edit" and change.get("add_flag") == "replaced":
        return "Marks the other fact as replaced. It stays, dimmed, with a link to this one."
    if op == "edit" and change.get("add_flag"):
        return f"Marks the other fact as {change['add_flag']}."
    if op == "edit":
        return "Edits the fact."
    if op == "delete":
        return "Deletes the fact."
    return f"{op}." if op else ""


def option_effect(option: Mapping[str, Json]) -> str:
    """What choosing an option of a conflict changes, in a sentence."""
    if option.get("question"):
        return ASK_EFFECT
    changes = option.get("changes")
    if not isinstance(changes, list) or not changes:
        return KEEP_EFFECT
    return " ".join(change_effect(c) for c in changes if isinstance(c, dict))
