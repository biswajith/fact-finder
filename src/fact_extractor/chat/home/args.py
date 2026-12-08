"""The arguments of `list_bids`, as a pydantic model (the schema the model is sent is generated from it, `chat/schema.py`)."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field, ValidationInfo, field_validator

from ...extract.label import STANDARD_KEYS
from ..args import Args

MAX_NAMES = 10
MAX_KEYS = 8
STATUSES = ("reading", "ready", "documents")
Key = Annotated[str, Field(json_schema_extra={"enum": list(STANDARD_KEYS)})]


class ListBidsArgs(Args):
    names: Annotated[list[str] | None, Field(description="words of the narrative proposals' names or IDs, any letter case", min_length=1, max_length=MAX_NAMES)] = None
    status: Annotated[str | None, Field(description="only narrative proposals in this state", json_schema_extra={"enum": list(STATUSES)})] = None
    due_before: Annotated[str | None, Field(description="a date written YYYY-MM-DD", pattern=r"^\d{4}-\d{2}-\d{2}$")] = None
    keys: Annotated[list[Key] | None, Field(description="standard keys, each one of the list in this tool's description", min_length=1, max_length=MAX_KEYS)] = None


    @field_validator("status", "keys", mode="after")
    @classmethod
    def _listed(cls, v: str | list[str] | None, info: ValidationInfo) -> str | list[str] | None:
        """A choice the schema lists is refused when it is not one of them (the schema is a hint to the model, not a check)."""
        allowed = STATUSES if info.field_name == "status" else STANDARD_KEYS
        wrong = [x for x in ([v] if isinstance(v, str) else v or []) if x not in allowed]
        if wrong:
            raise ValueError(f"{', '.join(wrong)} is not allowed")
        return v
