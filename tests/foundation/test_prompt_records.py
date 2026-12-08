"""Which wording of a prompt gave a stored answer (docs/archive/prompt-externalization-plan.md, phase 1): each module renders its own
prompt with stand-in inputs and hashes it. The hash follows every word of the prompt and nothing of the document."""

from __future__ import annotations

import pytest

from fact_extractor import playbooks
from fact_extractor.bid import breaches, group, pairs, relate
from fact_extractor.bid.manifest import BidDocument
from fact_extractor.domain.ids import prompt_hash
from fact_extractor.eval import annotate
from fact_extractor.extract import Config, Job, classify, pictures, speakers, xref
from fact_extractor.extract.pipeline import prompt_hashes
from fact_extractor.summaries import prompt as summary_prompt
from fact_extractor.summaries import writeup
from fact_extractor.summaries.sections import BY_KEY

RFP = playbooks.load("rfp")


def test_a_prompt_hash_is_twelve_hex_of_its_parts_in_order() -> None:
    h = prompt_hash("a", "b")
    assert len(h) == 12 and int(h, 16) >= 0
    assert h == prompt_hash("a", "b") != prompt_hash("b", "a") != prompt_hash("ab")


def test_an_extraction_records_each_kind_of_call_it_makes() -> None:
    joined = prompt_hashes(RFP, Job("d"))
    assert set(joined) == {"system", "label", "state", "check", "xref"}
    split = prompt_hashes(RFP, Job("d", Config(layers="split")))
    assert set(split) == {"system", "label", "key", "mentions", "state", "check", "xref"} and split["label"] != joined["label"]
    as_json = prompt_hashes(RFP, Job("d", Config(output="json")))
    assert as_json["label"] not in (joined["label"], prompt_hashes(RFP, Job("d", Config(output="json", json_shape="object")))["label"])
    call = prompt_hashes(playbooks.load("call-transcript"), Job("d"))
    assert set(call) == {"system", "label", "state"} and call["system"] != joined["system"]
    assert prompt_hashes(RFP, Job("d", known_keys={"other.key": "1"})) == joined  # the bid's own keys do not count


def _all() -> dict[str, str]:
    return {
        "xref": prompt_hashes(RFP, Job("d"))["xref"], "relate": relate.relate_prompt(relate.ALL_KINDS),
        "group": group.group_prompt("D"), "pair": pairs.pair_prompt(False), "depends": pairs.pair_prompt(True),
        "summary": summary_prompt.summary_prompt(BY_KEY["buyer"]), "writeup": writeup.writeup_prompt(),
        "picture": pictures.reading_prompt(), "classify": classify.classify_prompt(), "who": speakers.who_prompt(),
        "speakers": speakers.speakers_prompt(), "annotate": annotate.annotate_prompt(RFP), "rules": breaches.rules_prompt(),
    }


def test_a_changed_word_gives_another_hash(monkeypatch: pytest.MonkeyPatch) -> None:
    before = _all()
    assert len(set(before.values())) == len(before)
    monkeypatch.setattr(xref, "TASK", xref.TASK + " ")
    monkeypatch.setattr(relate, "SYSTEM", relate.SYSTEM + " ")
    monkeypatch.setattr(group, "GROUP_SYSTEM", group.GROUP_SYSTEM + " ")
    monkeypatch.setattr(pairs, "INSTRUCTIONS", pairs.INSTRUCTIONS + " ")
    monkeypatch.setattr(pairs, "DEPENDS", pairs.DEPENDS + " ")
    monkeypatch.setattr(summary_prompt, "KEEP_FIGURES", summary_prompt.KEEP_FIGURES + " ")
    monkeypatch.setattr(writeup, "WRITE_SYSTEM", writeup.WRITE_SYSTEM + " ")
    monkeypatch.setattr(pictures, "SYSTEM", pictures.SYSTEM + " ")
    monkeypatch.setattr(classify, "CLASSIFY_FORMAT", classify.CLASSIFY_FORMAT + " ")
    monkeypatch.setattr(speakers, "WHO_SYSTEM", speakers.WHO_SYSTEM + " ")
    monkeypatch.setattr(speakers, "SYSTEM", speakers.SYSTEM + " ")
    monkeypatch.setattr(annotate, "NONE", annotate.NONE + " ")
    monkeypatch.setattr(breaches, "RULES_SYSTEM", breaches.RULES_SYSTEM + " ")
    after = _all()
    assert {k for k in before if before[k] == after[k]} == set()


def test_a_manifest_record_without_the_field_loads_and_a_document_without_wordings_writes_none() -> None:
    d = BidDocument(1, "d1", "f", "a.pdf", "sha")
    assert d.prompts == {} and "prompts" not in d.to_json()
    again = BidDocument.from_json({k: v for k, v in {**d.to_json(), "prompts": {"who": "abc"}}.items()})
    assert again.prompts == {"who": "abc"} and again.to_json()["prompts"] == {"who": "abc"}
    assert BidDocument.from_json(d.to_json()).prompts == {}
