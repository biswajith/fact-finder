"""Which cases of a cases file can run on a store's bid (the facts they name are found). No model call.

    uv run python poc/chatspeed/resolvable.py evals/chat/durham.yaml runs-live
"""

from __future__ import annotations

import sys
from pathlib import Path

from fact_extractor.eval import chat_eval

ROOT = Path(__file__).resolve().parents[2]
lines, unresolved = chat_eval.listing(ROOT / sys.argv[2], sys.argv[1])
print(lines)
print("unresolved:", unresolved)
