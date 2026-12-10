"""A refusal written for the person: what they sent cannot be accepted, and the message says why and what to send. The API
answers it with 400 and its words (`api/errors.py`); any other ValueError is the server's own fault."""

from __future__ import annotations


class Refused(ValueError):
    """What was sent cannot be accepted; `str(e)` is the sentence to show. A ValueError, so code that catches ValueError
    (a chat tool turning an error into its result) still catches it."""
