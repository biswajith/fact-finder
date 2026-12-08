"""What the planned Overview adds to widgets: a scope by document type, the `changes` card counted from the ledger, and
`planned` on a definition. Everything stored before stays as it was."""

import pytest
from overviewkit import ledger_of
from widgetkit import widget_model

from fact_extractor.ledger import BadRequest
from fact_extractor.summaries import WidgetService
from fact_extractor.summaries import widgets as W

FIELDS = {"title": "Changes", "about": "What changed", "scope": {"playbooks": ["change-addendum"]}}


def test_a_scope_names_document_types_only_when_it_has_some():
    assert "playbooks" not in W.scope_of(None) and "playbooks" not in W.scope_of({"codes": ["D"], "playbooks": []})
    assert W.scope_of({"playbooks": ["call-transcript", "Bad Name", 3, "call-transcript", "deal-notes"]})["playbooks"] == ["call-transcript", "deal-notes"]


def test_only_the_facts_of_documents_of_those_types_join(tmp_path):
    facts = ledger_of(tmp_path).state().facts
    names = lambda scope: [f["fact_id"] for f in W.select(W.scope_of(scope), facts)]  # noqa: E731
    assert names({"playbooks": ["call-transcript"]}) == ["f_c1", "f_c2"]
    assert names({"playbooks": ["call-transcript", "deal-notes"], "codes": ["BUDGET", "ACTION"]}) == ["f_c2", "f_n2"]
    assert names({"playbooks": ["fill-in-template"]}) == []
    assert len(names({"codes": ["D"]})) == 4  # no document types: every fact of the codes, as before
    assert names({"playbooks": ["call-transcript"], "fact_ids": ["f_n1"]}) == ["f_n1"]  # a pinned list is exact


def test_a_definition_keeps_what_the_assistant_planned_it_as_only_when_it_says_so():
    plain = W.definition(FIELDS, shape="writeup", made="test")
    assert "planned" not in plain
    planned = W.definition(FIELDS, shape="changes", made="test", planned="changed")
    assert planned["planned"] == "changed" and planned["shape"] == "changes" and planned["columns"] == []
    with pytest.raises(BadRequest):
        W.checked_form({"shape": "changes"})  # a reader cannot ask for it


def test_the_changes_are_counted_from_what_each_document_changed():
    entries = [{"values": [{"key": "a"}, {"key": "b"}], "kept": [{"key": "c"}]}, {"values": [], "kept": []}, {"removed": [{"fact_id": "f"}]},
               {"kept": [{"key": "d"}, {"key": "e"}]}]
    assert W.changes_counts(entries) == {"documents": 3, "moved": 2, "kept": 3}
    assert W.changes_counts([]) == {"documents": 0, "moved": 0, "kept": 0}


async def test_the_changes_card_shows_counts_and_is_never_written(tmp_path):
    ledger = ledger_of(tmp_path)
    svc = WidgetService(widget_model())
    plain = W.add_own(ledger.bid, W.definition({**FIELDS, "scope": {"codes": ["D"]}}, shape="writeup", made="test"))
    d = W.add_own(ledger.bid, W.definition(FIELDS, shape="changes", made="test", planned="changed"))
    views = {v["id"]: v for v in svc.view(ledger)}
    assert views[d["id"]]["changes"] == W.changes_counts(ledger.document_changes()) and views[d["id"]]["planned"] == "changed"
    assert views[d["id"]]["fact_count"] == 1 and views[d["id"]]["stale"] is False and views[d["id"]]["writing"] is False
    assert views[plain["id"]]["changes"] is None and views[plain["id"]]["planned"] == ""
    with pytest.raises(BadRequest, match="nothing to write"):
        svc.write(ledger, d["id"])
    await svc.build(ledger, d["id"])  # a build is a no-op for it
    assert W.read_bid(ledger.bid)["written"] == {}
