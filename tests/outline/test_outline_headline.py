"""The parts a finding names, as the build events carry them."""

from fact_extractor.outline.building import finding_view

NAMES = {"S1": "Technical", "S2": "Pricing"}


def test_a_finding_carries_the_part_keys_it_names_and_its_words_use_titles():
    f = {"id": "M1-a", "check": "M1", "parts": ["S1", "S2"], "what": "S1 and S2 say the same", "state": "asked"}
    changes = [{"finding": "M1-a", "did": "Merged S2 into S1"}, {"finding": "other", "did": "x"}]
    assert finding_view(f, changes, NAMES) == {"kind": "finding", "id": "M1-a", "text": "Technical and Pricing say the same", "state": "question",
                                              "parts": ["S1", "S2"], "did": ["Merged Pricing into Technical"]}
    assert finding_view({**f, "parts": []}, [], NAMES)["parts"] == []
