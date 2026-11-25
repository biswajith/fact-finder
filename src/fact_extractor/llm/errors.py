"""What a model call can fail with."""

from __future__ import annotations


class RateLimited(Exception):
    """HTTP 429."""


class CallFailed(Exception):
    """Any other API error or timeout."""


class ModelUnavailable(Exception):
    """No model can be reached (for example the API key is missing). The message is shown to the user."""
