"""The category definitions, their precedence and the flag tests: the words every playbook shares.

The definitions, PRECEDENCE and FLAG_TESTS are read by the extractor, the unit-label pipeline and the label tools, so
all of them read the categories and the flags the same way.
The words live in `shared/categories.md` and `shared/flags.md`; the codes, their order and the precedence are here, because
code reads them. Their bytes are part of the prompts, pinned by the prompt snapshot
(tests/test_prompt_snapshot.py, tests/fixtures/prompts/).
"""

from __future__ import annotations

from ..text.templates import load_sections

_PACKAGE = "fact_extractor.playbooks"
_CORE_CODES = ("B", "C", "G", "X", "D", "S", "E", "R", "Q")
_EXTRA_CODES = ("PRIORITY", "DECIDER", "BUDGET", "QUESTION", "COMPETITOR", "ACTION")
_CORE_FLAGS = ("post-award", "risk", "unclear")
_OTHER_FLAGS = ("tentative", "precedence")

_CATEGORIES = load_sections(_PACKAGE, "shared/categories.md", names=_CORE_CODES + _EXTRA_CODES)
_FLAGS = load_sections(_PACKAGE, "shared/flags.md", names=_CORE_FLAGS + _OTHER_FLAGS)

CORE_DEFINITIONS: dict[str, str] = {c: _CATEGORIES[c] for c in _CORE_CODES}

# When a statement fits more than one code, the first of these wins.
PRECEDENCE: tuple[str, ...] = ("X", "G", "D", "S", "E", "C", "R", "B")

# The tests for the flags the model decides. `Playbook.system()` puts them in the prompt.
CORE_FLAG_TESTS: dict[str, str] = {f: _FLAGS[f] for f in _CORE_FLAGS}

# The codes only the transcript and notes playbooks use; the others are CORE_DEFINITIONS.
EXTRA_DEFINITIONS: dict[str, str] = {c: _CATEGORIES[c] for c in _EXTRA_CODES}

# Flag tests the RFP playbook does not use. The tests for the flags the RFP uses stay in CORE_FLAG_TESTS.
FLAG_TESTS: dict[str, str] = {**CORE_FLAG_TESTS, **{f: _FLAGS[f] for f in _OTHER_FLAGS}}


def definition(code: str) -> str:
    """The one-line definition of a category code, from the shared set or the new codes."""
    return CORE_DEFINITIONS.get(code) or EXTRA_DEFINITIONS[code]
