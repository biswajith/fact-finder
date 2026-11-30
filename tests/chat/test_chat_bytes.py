"""What the model is sent equals the golden recording of the old code: the tool lists (generated from pydantic models now), the
system prompt and the state message. The scripted turn that uses them is in tests/golden."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fixtures" / "golden"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "golden"))
import load  # noqa: E402
import test_old_matches as golden  # noqa: E402

from fact_extractor.chat.prompt import system_prompt  # noqa: E402
from fact_extractor.chat.tools import PLAN_TOOL_SPECS, TOOL_SPECS  # noqa: E402

GOLD = golden.with_about(load.read("chat_turn"))  # with the intended differences since the recording


def test_the_tool_lists_generated_from_the_argument_models_equal_the_hand_written_ones():
    assert TOOL_SPECS == GOLD["tool_specs"]["TOOL_SPECS"]
    assert PLAN_TOOL_SPECS == GOLD["tool_specs"]["LISTED_TOOL_SPECS"]
    assert [t["function"]["name"] for t in PLAN_TOOL_SPECS[-2:]] == ["update_plan", "propose_plan"]


def test_the_system_prompt_is_the_recorded_one():
    assert system_prompt() == GOLD["system_prompt"]
