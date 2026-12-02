"""The names the harness (`unit_facts` skill) imports keep their meaning (25f8f7c:docs/rewrite/PLAN.md, decision 8).

If one of these tests has to change, the harness has to change with it: say so in the commit.
"""

from __future__ import annotations

import dataclasses
import inspect
import subprocess
import sys
import typing

import pytest

from fact_extractor import api, llm, models


def _fields(cls: type) -> list[tuple[str, str]]:
    return [(f.name, str(f.type)) for f in dataclasses.fields(cls)]


def test_api_names_import() -> None:
    from fact_extractor.api import LabelledFact, LabelResult, SourceUnit, label_units  # noqa: F401


def test_source_unit_is_the_callers_unit() -> None:
    assert dataclasses.is_dataclass(api.SourceUnit) and api.SourceUnit.__dataclass_params__.frozen  # type: ignore[attr-defined]
    assert [n for n, _ in _fields(api.SourceUnit)] == ["key", "text", "kind", "page", "page_label", "section", "speaker", "side"]
    defaults = {f.name: f.default for f in dataclasses.fields(api.SourceUnit)}
    assert defaults["speaker"] == "" and defaults["side"] == ""
    unit = api.SourceUnit("k", "Text.", "sentence", 1, "1", "")
    assert unit.key == "k"


def test_labelled_fact_and_result_fields() -> None:
    assert [n for n, _ in _fields(api.LabelledFact)] == [
        "category", "text", "unit_keys", "flags", "status", "problems", "conflicts_with"]
    assert [n for n, _ in _fields(api.LabelResult)] == ["facts", "calls", "failed_calls", "input_tokens", "output_tokens"]
    assert api.LabelledFact.__dataclass_params__.frozen and api.LabelResult.__dataclass_params__.frozen  # type: ignore[attr-defined]


def test_label_units_signature() -> None:
    sig = inspect.signature(api.label_units)
    assert list(sig.parameters) == ["doc_id", "units", "client", "votes"]
    assert sig.parameters["votes"].kind is inspect.Parameter.KEYWORD_ONLY and sig.parameters["votes"].default == 3
    assert inspect.iscoroutinefunction(api.label_units)


def test_llm_names_import_with_their_fields() -> None:
    from fact_extractor.llm import CallFailed, LLMClient, RateLimited, Request, Response  # noqa: F401

    assert issubclass(CallFailed, Exception) and issubclass(RateLimited, Exception)
    assert not issubclass(CallFailed, RateLimited) and not issubclass(RateLimited, CallFailed)
    assert [n for n, _ in _fields(llm.Request)] == ["system", "document", "task", "effort", "max_output_tokens", "cache_key", "schema"]
    request = llm.Request("s", "d", "t")
    assert (request.effort, request.max_output_tokens, request.cache_key, request.schema) == ("low", 3000, None, None)
    assert [n for n, _ in _fields(llm.Response)] == ["text", "truncated", "usage"]
    assert list(inspect.signature(LLMClient.complete).parameters) == ["self", "request", "on_text"]
    assert inspect.iscoroutinefunction(LLMClient.complete)


def test_models_usage_and_categories() -> None:
    from fact_extractor.models import CATEGORIES, Usage

    assert [n for n, _ in _fields(Usage)] == ["input_tokens", "cached_tokens", "output_tokens"]
    usage = Usage()
    assert (usage.input_tokens, usage.cached_tokens, usage.output_tokens) == (0, 0, 0)
    assert list(CATEGORIES) == ["B", "C", "G", "X", "D", "S", "E", "R", "Q", "PRIORITY", "DECIDER", "BUDGET", "QUESTION", "COMPETITOR", "ACTION"]
    assert CATEGORIES["D"] == "date"


def test_the_response_carries_the_models_usage() -> None:
    hints = typing.get_type_hints(llm.Response)
    assert hints["usage"] is models.Usage


@pytest.mark.parametrize("module", ["fact_extractor.api", "fact_extractor.llm", "fact_extractor.models"])
def test_the_contract_modules_load_no_pdf_or_model_library(module: str) -> None:
    code = f"import sys, {module}\nbad = [m for m in ('pymupdf', 'fitz', 'openai', 'langchain_openai') if m in sys.modules]\nassert not bad, bad\n"
    subprocess.run([sys.executable, "-c", code], check=True, capture_output=True)
