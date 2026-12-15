"""SUGGEST (bid/suggest.py): the answers a model suggests for open conflicts, checked and stored by what the conflict says."""

from bidkit import FAST
from conftest import ScriptedClient, task_name

from fact_extractor.bid import suggest as S
from fact_extractor.llm import CallFailed


def brief(n: int, text: str = "Notice is 30 days.") -> dict:
    return {"id": f"d:{n}", "origin": "pair", "question": "Which of these should stand?", "title": f"Title {n}", "description": f"Description {n}.",
            "sources": [{"fact_id": f"f{n}", "doc_label": "Doc A", "section": "Terms", "page": "3", "text": text, "said": ""}], "sides": []}


def answering(lines: str, seen: list[str] | None = None):
    def handler(req):
        if not task_name(req).startswith("SUGGEST"):
            return "END|0\n"
        if seen is not None:
            seen.append(req.task)
        return lines
    return handler


TWO = "K1|Keep the first|It is the later document\nK1|Use the second|It is firmer\nEND|2\n"


def test_the_task_shows_every_source_in_full_and_its_place():
    long = "word " * 200
    task = S.suggest_task([brief(1, long.strip())])
    assert long.strip() in task and "source [Doc A, Terms, page 3]:" in task and task.startswith("TASK SUGGEST") and "\nK1\n" in task


def test_the_answer_keeps_two_to_four_answers_for_a_conflict_in_range_and_drops_the_rest():
    answer = ("K1|A|a\nK1|B|b\nK1||nothing\nK1|A|again\n"          # empty answer dropped, repeat kept once
              "K2|only one|x\n"                                      # too few
              "K3|1|x\nK3|2|x\nK3|3|x\nK3|4|x\nK3|5|x\n"             # too many
              "K9|A|a\nK9|B|b\n"                                     # not in the batch
              "K4|Not a real conflict: they differ|y\nK4|Ask the buyer|z\nEND|13")
    assert S.parse_suggestions(answer, 4) == {1: [{"label": "A", "why": "a"}, {"label": "B", "why": "b"}],
                                              4: [{"label": "Not a real conflict: they differ", "why": "y"}, {"label": "Ask the buyer", "why": "z"}]}


async def test_suggestions_are_stored_with_the_hash_the_prompt_and_the_calls_and_asked_once():
    seen: list[str] = []
    ask = ScriptedClient(answering(TWO, seen))
    got = await S.check_suggest([brief(1)], ask, cfg=FAST)
    assert got["conflicts"] == {"d:1": {"hash": S.brief_hash(brief(1)), "suggestions": [
        {"label": "Keep the first", "why": "It is the later document"}, {"label": "Use the second", "why": "It is firmer"}]}}
    assert got["asked"] and got["prompt"] == S.suggest_prompt() and len(got["calls"]) == 1 and len(seen) == 1
    again = await S.check_suggest([brief(1)], ask, stored=got, cfg=FAST)
    assert again["conflicts"] == got["conflicts"] and not again["asked"] and len(seen) == 1


async def test_only_a_conflict_whose_words_changed_or_a_new_one_is_asked_and_a_gone_one_is_dropped():
    seen: list[str] = []
    first = await S.check_suggest([brief(1), brief(2)], ScriptedClient(answering(TWO + TWO.replace("K1", "K2"), seen)), cfg=FAST)
    assert len(seen) == 1 and set(first["conflicts"]) == {"d:1", "d:2"}
    seen.clear()
    got = await S.check_suggest([brief(1, "Notice is 45 days."), brief(2), brief(3)], ScriptedClient(answering(TWO + TWO.replace("K1", "K2"), seen)),
                                stored=first, cfg=FAST)
    assert len(seen) == 1 and "Notice is 45 days." in seen[0] and "Title 2" not in seen[0] and "Title 3" in seen[0]
    assert set(got["conflicts"]) == {"d:1", "d:2", "d:3"} and got["conflicts"]["d:2"] == first["conflicts"]["d:2"]
    assert got["conflicts"]["d:1"]["hash"] == S.brief_hash(brief(1, "Notice is 45 days."))
    gone = await S.check_suggest([brief(2)], ScriptedClient(answering("END|0\n", seen)), stored=got, cfg=FAST)
    assert set(gone["conflicts"]) == {"d:2"}


async def test_a_change_of_the_prompt_asks_again(monkeypatch):
    seen: list[str] = []
    ask = ScriptedClient(answering(TWO, seen))
    base = await S.check_suggest([brief(1)], ask, cfg=FAST)
    monkeypatch.setattr(S, "SUGGEST_SYSTEM", S.SUGGEST_SYSTEM + " ")
    assert (await S.check_suggest([brief(1)], ask, stored=base, cfg=FAST))["asked"] and len(seen) == 2


async def test_conflicts_go_in_batches_of_batch_and_numbers_restart_in_each():
    many = [brief(n) for n in range(1, 46)]
    seen: list[str] = []
    got = await S.check_suggest(many, ScriptedClient(answering(TWO, seen)), cfg=FAST)
    assert len(seen) == 3 and [t.count("\ntitle:") for t in seen] == [20, 20, 5] and all("\nK1\n" in t for t in seen)
    assert set(got["conflicts"]) == {"d:1", "d:21", "d:41"}  # the first of each batch had answers


async def test_no_client_asks_nothing_and_keeps_what_is_stored():
    base = await S.check_suggest([brief(1)], ScriptedClient(answering(TWO)), cfg=FAST)
    got = await S.check_suggest([brief(1), brief(2)], None, stored=base, cfg=FAST)
    assert got["conflicts"] == base["conflicts"] and not got["asked"]
    assert (await S.check_suggest([brief(1)], None))["conflicts"] == {}


async def test_a_failed_batch_keeps_the_stored_entries_of_its_conflicts_and_the_next_run_asks_again():
    first = await S.check_suggest([brief(1)], ScriptedClient(answering(TWO)), cfg=FAST)
    changed = [brief(1, "Notice is 45 days."), brief(2)]
    got = await S.check_suggest(changed, ScriptedClient(lambda r: CallFailed("down")), stored=first, cfg=FAST)
    assert got["conflicts"] == first["conflicts"] and got["prompt"] == first["prompt"] and got["asked"]
    seen: list[str] = []
    later = await S.check_suggest(changed, ScriptedClient(answering(TWO + TWO.replace("K1", "K2"), seen)), stored=got, cfg=FAST)
    assert len(seen) == 1 and set(later["conflicts"]) == {"d:1", "d:2"}


def test_suggestions_show_only_when_the_conflict_still_says_what_they_were_made_for():
    stored = {"conflicts": {"d:1": {"hash": S.brief_hash(brief(1)), "suggestions": [{"label": "A", "why": "a"}, {"label": "B", "why": "b"}]}}}
    assert S.current(stored, brief(1)) == [{"label": "A", "why": "a"}, {"label": "B", "why": "b"}]
    assert S.current(stored, brief(1, "Notice is 45 days.")) == [] and S.current(stored, brief(2)) == [] and S.current({}, brief(1)) == []
