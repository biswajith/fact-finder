"""The role the user picked under "Acting as", told to the model by code with every message (both chats). Only a company-rule conflict
belongs to anyone: it waits for its rule's approver, a role. The role is per message and is not kept in the conversation."""

from __future__ import annotations

from ..text.templates import fill, load

ACTING_AS = load("fact_extractor.chat", "prompts/acting-as.md", slots=("role",))
NO_ROLE = load("fact_extractor.chat", "prompts/acting-as-none.md")


def acting_as_note(role: str) -> str:
    """The note for the model: who the user is acting as and which conflicts are theirs, or that no role is picked."""
    role = " ".join(role.split())
    return fill(ACTING_AS, role=role) if role else NO_ROLE
