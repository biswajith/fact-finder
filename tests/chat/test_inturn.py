"""The writing tools' completion client writes each call into the turn's log: tokens from the client's own call log, the
error text when the call fails. No model is called."""

import pytest

from fact_extractor.chat.inturn import InTurnLog
from fact_extractor.chat.log import TurnLog
from fact_extractor.domain.records import Rec
from fact_extractor.domain.usage import Usage
from fact_extractor.llm import CallFailed, CallLog


class Sink:
    def __init__(self) -> None:
        self.events: list[Rec] = []

    def append_events(self, sid: str, events: list[Rec]) -> None:
        self.events += events


class Inner:
    """A completion client that records its call in a call log, as the real one does, or fails."""

    def __init__(self, log: CallLog | None, *, record: tuple[str, Usage] | None = None, error: Exception | None = None) -> None:
        if log is not None:
            self.log = log
        self._log, self._record, self._error = log, record, error

    async def ask(self, system: str, user: str, purpose: str = "", *, effort: str | None = None, max_tokens: int | None = None) -> str:
        if self._log is not None and self._record is not None:
            self._log.record(self._record[0], "gpt-5.4", self._record[1], seconds=0.1)
        if self._error is not None:
            raise self._error
        return "the answer"


async def asked(inner: Inner, purpose: str = "WRITEUP_PLAN") -> tuple[list[Rec], str]:
    sink = Sink()
    answer = await InTurnLog(inner, TurnLog(sink, "s1")).ask("sys", "user", purpose)
    return [e for e in sink.events if e["event"] == "llm_call"], answer


async def test_a_call_is_logged_with_the_tokens_the_client_recorded() -> None:
    log = CallLog()
    log.record("WRITEUP_PLAN", "gpt-5.4", Usage(5, 0, 5), seconds=0.1)  # an earlier call: not this one
    [call], answer = await asked(Inner(log, record=("WRITEUP_PLAN", Usage(100, 40, 7, 3))))
    assert answer == "the answer"
    assert (call["purpose"], call["input_tokens"], call["cached_tokens"], call["output_tokens"], call["model"]) == (
        "writeup_plan", 100, 40, 7, "gpt-5.4")
    assert call["cache_write_tokens"] == 3 and call["text_chars"] == len("the answer") and "error" not in call


async def test_only_an_entry_of_the_calls_own_purpose_gives_its_tokens() -> None:
    [call], _ = await asked(Inner(CallLog(), record=("WRITEUP_WRITE", Usage(100, 40, 7))), purpose="WRITEUP_PLAN")
    assert call["purpose"] == "writeup_plan" and "input_tokens" not in call and "model" not in call


async def test_a_client_with_no_call_log_is_logged_with_its_seconds_only() -> None:
    [call], answer = await asked(Inner(None))
    assert answer == "the answer" and call["seconds"] >= 0
    assert "input_tokens" not in call and "model" not in call


async def test_a_failed_call_is_logged_with_its_error_and_raised_again() -> None:
    sink = Sink()
    inner = Inner(CallLog(), error=CallFailed("boom"))
    with pytest.raises(CallFailed, match="boom"):
        await InTurnLog(inner, TurnLog(sink, "s1")).ask("sys", "user", "WIDGET_TABLE")
    [call] = [e for e in sink.events if e["event"] == "llm_call"]
    assert call["purpose"] == "widget_table" and call["error"] == "CallFailed: boom" and call["text_chars"] == 0


async def test_a_long_error_is_cut_to_300_characters() -> None:
    sink = Sink()
    with pytest.raises(CallFailed):
        await InTurnLog(Inner(None, error=CallFailed("x" * 1000)), TurnLog(sink, "s1")).ask("sys", "user", "WRITEUP_WRITE")
    [call] = [e for e in sink.events if e["event"] == "llm_call"]
    assert len(call["error"]) == 300 and call["error"].startswith("CallFailed: xxx")


async def test_an_entry_the_log_already_had_before_the_call_is_not_this_calls_tokens() -> None:
    log = CallLog()
    log.record("WRITEUP_PLAN", "gpt-5.4", Usage(5, 0, 5), seconds=0.1)
    [call], _ = await asked(Inner(log))  # this call records nothing
    assert "input_tokens" not in call
