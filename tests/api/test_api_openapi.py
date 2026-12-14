"""The committed `web/openapi.json` (the source of the frontend's generated types) is the schema of the app as it is now."""

import importlib.util
import json
from pathlib import Path

from fact_extractor.api.wire import Refusal

ROOT = Path(__file__).resolve().parents[2]


def test_the_committed_schema_is_the_apps_schema():
    spec = importlib.util.spec_from_file_location("openapi_script", ROOT / "scripts" / "openapi.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    committed = json.loads((ROOT / "web" / "openapi.json").read_text(encoding="utf-8"))
    assert module.schema() == committed, "run `npm --prefix web run gen:types` and commit web/openapi.json and web/src/api.gen.ts"


def test_every_api_route_has_a_typed_response():
    paths = json.loads((ROOT / "web" / "openapi.json").read_text(encoding="utf-8"))["paths"]
    untyped = [(m, p) for p, ms in paths.items() for m, op in ms.items()
               if op["responses"].get("200", {}).get("content", {}).get("application/json", {}).get("schema") in (None, {})
               and "204" not in op["responses"]  # no content, by design (clearing the outline)
               and "csv" not in p and "xlsx" not in p and "pages" not in p and not p.endswith("/chat")
               and not p.endswith("/pictures/{picture_file}")  # an image, like the page images
               and not p.endswith("/calendars/{calendar_id}/file")  # the .ics file, like the csv
               and not p.endswith("/tables/{table_id}/file")  # the CSV file, like it
               and not p.endswith("/conflicts/buyer-questions")  # a .docx or .csv file, like them
               and not p.endswith("/outlines/{outline_id}/outline.md")  # the Markdown file, like it
               and not p.endswith("/overview/stream")]  # a text/event-stream of the cards being written, like the chat's
    assert untyped == []


def test_no_operation_declares_422_and_every_one_declares_the_refusal():
    spec = json.loads((ROOT / "web" / "openapi.json").read_text(encoding="utf-8"))
    for path, methods in spec["paths"].items():
        for method, op in methods.items():
            assert "422" not in op["responses"], (method, path)
            assert op["responses"]["4XX"]["content"]["application/json"]["schema"] == {"$ref": "#/components/schemas/Refusal"}, (method, path)
    assert "HTTPValidationError" not in spec["components"]["schemas"]


async def test_a_malformed_body_is_a_400_in_the_declared_shape(c):
    r = await c.post("/api/bids", json={"name": 5})
    assert r.status_code == 400
    Refusal.model_validate(r.json())
    assert r.json()["detail"].startswith("invalid request: name")
    assert (await c.post("/api/bids", json={"name": "x", "bogus": 1})).status_code == 400


READ_BY_THE_PAGES = {
    "FactView": {"relations", "votes", "agreement", "playbook", "conflicts", "problems", "replaced_by", "stale", "original", "resolution"},
    "CitationView": {"speaker", "side"},
    "ChangeView": {"before", "choice", "conflict_title", "description", "fact_page", "undone_at", "undone_source", "effects", "value_name",
                   "picks", "undoable"},
    "ChatMessageView": {"id", "at", "tools", "conflict_ids", "planning"},
    "HomeMessageView": {"id", "at", "tools", "conflict_ids", "planning"},
    "ConflictView": {"resolution", "asked"},
    "ToolStepView": {"name", "label", "ok", "args", "summary"},
    "PlanningView": {"status", "findings", "assumed", "steps", "changes"},
    "RelationView": {"id", "kind", "from", "to", "rejected"},
    "RelationEndView": {"doc_id", "unit", "fact_id"},
    "FactOriginalView": {"text", "category", "flags", "note"},
    "FactResolutionView": {"conflict_id", "label", "text", "at"},
    "ConflictAnswerView": {"option", "options", "label", "text", "at"},
    "OtherValueView": {"value", "why", "fact_ids"},
}


def test_the_fields_the_pages_read_are_in_the_schema():
    schemas = json.loads((ROOT / "web" / "openapi.json").read_text(encoding="utf-8"))["components"]["schemas"]
    for name, fields in READ_BY_THE_PAGES.items():
        assert fields <= set(schemas[name]["properties"]), (name, fields - set(schemas[name]["properties"]))


def test_a_field_sent_only_when_the_record_has_it_is_optional_in_the_schema():
    schemas = json.loads((ROOT / "web" / "openapi.json").read_text(encoding="utf-8"))["components"]["schemas"]
    fact = schemas["FactView"]
    assert not {"relations", "votes", "stale", "original"} & set(fact["required"])
    assert all("default" not in fact["properties"][n] for n in ("relations", "votes", "stale"))
    assert "default" in fact["properties"]["status"] and "rejected" not in schemas["RelationView"]["required"]


def test_the_rows_of_the_developer_report_the_timeline_and_the_sessions_are_typed():
    spec = json.loads((ROOT / "web" / "openapi.json").read_text(encoding="utf-8"))
    schemas = spec["components"]["schemas"]
    ref = "#/components/schemas/"
    assert schemas["DevReport"]["properties"]["documents"]["items"] == {"$ref": ref + "DevDocumentRow"}
    assert schemas["DevReport"]["properties"]["cards"]["items"] == {"$ref": ref + "DevCardRow"}
    assert schemas["TimelineView"]["properties"]["rows"]["items"] == {"$ref": ref + "TimelineRowView"}
    listed = spec["paths"]["/api/bids/{bid}/chat/sessions"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    assert listed["items"] == {"$ref": ref + "SessionRowView"}
    assert set(schemas["SessionRowView"]["properties"]) == {"session_id", "started", "run", "turns", "totals", "faults", "current"}
