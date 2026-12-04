"""scripts/golden_store.py: the golden Durham bid as a built runs folder, so every case of evals/chat/durham.yaml resolves."""

import importlib.util
import sys
from pathlib import Path

from fact_extractor.eval import chat_eval as E

REPO = Path(__file__).resolve().parents[1]


def load():
    spec = importlib.util.spec_from_file_location("golden_store", REPO / "scripts" / "golden_store.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["golden_store"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_every_durham_case_resolves_on_the_golden_store(tmp_path):
    store = load().make(tmp_path / "runs-golden")
    text, unresolved = E.listing(store, REPO / "evals" / "chat" / "durham.yaml")
    assert unresolved == 0, text


def test_a_folder_the_script_did_not_make_is_not_replaced(tmp_path):
    import pytest

    (tmp_path / "keep").mkdir()
    with pytest.raises(SystemExit):
        load().make(tmp_path / "keep")
