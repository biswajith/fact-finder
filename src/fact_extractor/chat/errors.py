"""What a tool refuses: an error message that goes back to the model as the tool's result."""

from __future__ import annotations

from ..ledger import LedgerError


class ToolError(LedgerError):
    """A tool call that cannot run (bad arguments, a guard, a plan rule). The loop never raises it: it is the result."""
