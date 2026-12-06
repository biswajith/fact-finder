"""The one refusal of the outline: bad input or a list that does not add up. The message says what was wrong and what to send."""

from __future__ import annotations


class OutlineError(ValueError):
    """The outline cannot be made, placed or checked as asked."""
