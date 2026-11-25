"""Category definitions and their precedence, re-exported from `playbooks/definitions.py` for the callers that
have not moved. The system prompt of the earlier pipeline (`SYSTEM`) is gone: golden.py reads the rfp playbook."""

from __future__ import annotations

from .playbooks.definitions import CORE_DEFINITIONS as DEFINITIONS
from .playbooks.definitions import CORE_FLAG_TESTS as FLAG_TESTS
from .playbooks.definitions import PRECEDENCE
