"""The settings of one extraction: how many votes, how large a call, how many calls at once, how long to wait."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    votes: int = 3
    units_per_label_call: int = 60
    units_per_state_call: int = 40
    max_parallel: int = 48  # every call of the one round at once on a ~50-page RFP
    label_max_output_tokens: int = 4000
    state_max_output_tokens: int = 6000
    check_max_output_tokens: int = 8000
    call_timeout: float = 120.0
    warmup_timeout: float = 10.0  # wait at most this long for the first call to stream
    rate_limit_retries: int = 5
    backoff_base: float = 1.0
    keys: bool = True  # LABEL also gives a unit that states a value its key and value
    statements: bool = True
    check: bool = True
    xref: bool = True  # the cross-reference call; its facts are checked in code
    xref_max_output_tokens: int = 12000  # reasoning counts against it; 8000 was cut once on a long document
    # Temporary: the bid-level GROUP (bidgroup.py) still reads these. Phase 3 moves them to bid/.
    grouping: bool = True
    group_max_output_tokens: int = 4000
    group_min_facts: int = 4  # a category with fewer facts is not worth a call
