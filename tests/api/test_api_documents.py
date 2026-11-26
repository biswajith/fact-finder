"""The document routes: upload and its checks, change, remove, the lines of a call, and who speaks. Offline: the models are
scripted (the small one says what a file is and who speaks)."""

import pytest
from apikit import bid_with_pdf, client
from apikit_bids import CALL, NOTES, make_app, small_model, speaker_model, upload
from conftest import ScriptedClient, task_name

from fact_extractor.api import documents


@pytest.fixture
def root(tmp_path):
    return tmp_path / "runs"


@pytest.fixture
async def c(root):
    async with client(make_app(root)) as c:
        await c.post("/api/bids", json={"name": "Ulster"})
        yield c


@pytest.fixture
async def keyless(root):
    """An app with no key: no small model."""
    async with client(make_app(root, small=None, reader=None)) as c:
        await c.post("/api/bids", json={"name": "Ulster"})
        yield c


# --- upload ---------------------------------------------------------------------------------


async def test_an_upload_is_stored_and_proposed(c, root):
    r = await upload(c, "ulster", "deal.md", NOTES)
    assert r.status_code == 200
    doc = r.json()
    assert (doc["no"], doc["doc_id"], doc["playbook"], doc["issue_date"], doc["status"], doc["confirmed"]) == (
        1, "deal", "deal-notes", "2026-08-14", "uploaded", False)
    assert doc["proposed"]["by"] == "model" and doc["missing"] == ["type not confirmed"]
    assert (root / "_bids" / "ulster" / "files" / doc["file"]).read_bytes() == NOTES
    [got] = (await c.get("/api/bids/ulster")).json()["documents"]
    assert got == doc


async def test_uploads_are_checked(c, root):
    r = await upload(c, "ulster", "tool.exe", b"MZ")
    assert r.status_code == 400 and r.json()["detail"] == "this file type is not supported"
    assert (await upload(c, "ulster", "", b"x")).status_code == 400
    assert (await upload(c, "ulster", "noext", b"x")).status_code == 400
    assert (await c.post("/api/bids/ulster/documents", content=b"# x\n")).status_code == 400  # no name at all
    bad = await upload(c, "ulster", "a.pdf", b"not a pdf")
    assert bad.status_code == 400 and "PDF" in bad.json()["detail"]
    assert (await upload(c, "ulster", "a.pdf", b"%PDF-1.4 nonsense")).status_code == 400
    for name, data in (("a.md", b" \n"), ("a.xlsx", b"not a workbook"), ("a.docx", b"not a document")):
        r = await upload(c, "ulster", name, data)
        assert r.status_code == 400 and r.json()["detail"] == "the file could not be read", name
    assert (await c.get("/api/bids/ulster")).json()["documents"] == []  # nothing refused was kept
    assert not list((root / "_bids" / "ulster").glob("files/*"))


async def test_a_text_file_that_is_not_utf8_is_unreadable(c):
    r = await upload(c, "ulster", "a.txt", b"\xff\xfe\x00bad")
    assert r.status_code == 400 and r.json()["detail"] == "the file could not be read"


async def test_a_text_file_that_is_not_utf8_is_refused(c):
    r = await upload(c, "ulster", "a.txt", b"\xff\xfe\x00bad")
    assert r.status_code == 400 and (await c.get("/api/bids/ulster")).json()["documents"] == []


async def test_the_same_file_twice_is_refused_and_a_path_in_the_name_is_cut_off(c):
    assert (await upload(c, "ulster", "deal.md", NOTES)).status_code == 200
    dup = await upload(c, "ulster", "again.md", NOTES)
    assert dup.status_code == 400 and dup.json()["detail"] == "this file is already in the bid"
    assert (await upload(c, "ulster", "../../evil.md", b"# other\n")).json()["file"] == "2_evil.md"
    assert (await upload(c, "ulster", "C:\\Users\\me\\win.md", b"# win\n")).json()["file_name"] == "win.md"
    assert (await upload(c, "ulster", "UPPER.MD", b"# up\n")).status_code == 200  # the type is read without regard to case


async def test_a_file_of_the_same_name_gets_its_own_document_id(c):
    assert (await upload(c, "ulster", "deal.md", NOTES)).json()["doc_id"] == "deal"
    assert (await upload(c, "ulster", "deal.md", b"# Another deal\n\nOther.\n")).json()["doc_id"] == "deal-2"


async def test_a_pdf_upload_is_stored_with_its_page_count(c):
    from apikit_bids import RFP

    doc = (await upload(c, "ulster", "RFP.pdf", RFP)).json()
    assert (doc["doc_id"], doc["playbook"], doc["pages"]) == ("RFP", "rfp", 1)


async def test_an_upload_over_the_cap_is_413_by_its_declared_size_and_by_what_arrives(c, monkeypatch):
    monkeypatch.setattr(documents, "MAX_UPLOAD", 10)
    big = b"# " + b"x" * 40
    r = await c.post("/api/bids/ulster/documents", params={"name": "big.md"}, content=big)  # content-length is sent
    assert r.status_code == 413 and r.json()["detail"] == "the file is larger than 100 MB"

    async def chunks():  # no content-length: the stream is counted as it comes
        for _ in range(5):
            yield b"x" * 8

    r = await c.post("/api/bids/ulster/documents", params={"name": "big.md"}, content=chunks())
    assert r.status_code == 413
    assert (await c.get("/api/bids/ulster")).json()["documents"] == []
    assert (await c.post("/api/bids/ulster/documents", params={"name": "ok.md"}, content=b"# 12\n")).status_code == 200  # 5 <= 10


async def test_the_cap_is_a_hundred_megabytes_and_the_type_is_checked_first():
    assert documents.MAX_UPLOAD == 100 * 1024 * 1024
    assert ".pdf" in documents.UPLOAD_TYPES and ".exe" not in documents.UPLOAD_TYPES


async def test_a_wrong_type_is_refused_before_the_size_is_looked_at(c, monkeypatch):
    monkeypatch.setattr(documents, "MAX_UPLOAD", 10)
    r = await c.post("/api/bids/ulster/documents", params={"name": "a.exe"}, content=b"x" * 50)
    assert r.status_code == 400  # not 413


async def test_the_model_classifies_at_upload_and_its_failure_leaves_the_rules(root):
    seen = []

    def classify_handler(req):
        seen.append(task_name(req))
        return "deal-notes|-|2026-08-14"

    async with client(make_app(root, small=ScriptedClient(classify_handler))) as c:
        await c.post("/api/bids", json={"name": "Ulster"})
        doc = (await upload(c, "ulster", "x.md", NOTES)).json()
        assert seen == ["CLASSIFY"] and doc["proposed"]["by"] == "model" and doc["playbook"] == "deal-notes"
    boom = ScriptedClient(lambda r: RuntimeError("down"))
    async with client(make_app(root, small=boom)) as c:
        await c.post("/api/bids", json={"name": "Second"})
        r = await upload(c, "second", "x.md", NOTES)
        doc = r.json()
        assert r.status_code == 200 and doc["proposed"]["by"] == "rules" and doc["issue_date"] == "2026-08-14"
    assert boom.requests  # it was asked


async def test_without_a_key_an_upload_keeps_what_the_rules_proposed(keyless):
    doc = (await upload(keyless, "ulster", "deal.md", NOTES)).json()
    assert doc["proposed"]["by"] == "rules" and doc["issue_date"] == "2026-08-14"
    assert doc["playbook"] == "rfp"  # the rules cannot tell a note from an RFP: the user says
    call = (await upload(keyless, "ulster", "call.json", CALL)).json()
    assert call["proposed"]["by"] == "rules" and call["speakers"] == [] and call["voices"] is None


# --- change and remove ----------------------------------------------------------------------


async def test_patch_a_document(c):
    await upload(c, "ulster", "deal.md", NOTES)
    got = (await c.patch("/api/bids/ulster/documents/1", json={"confirmed": True, "issue_date": "2026-09-01"})).json()
    assert got["confirmed"] is True and got["issue_date"] == "2026-09-01" and got["missing"] == []
    assert (await c.patch("/api/bids/ulster/documents/1", json={"doc_id": " Renamed "})).json()["doc_id"] == "Renamed"
    assert (await c.patch("/api/bids/ulster/documents/1", json={"issue_date": None})).json()["issue_date"] is None
    assert (await c.patch("/api/bids/ulster/documents/1", json={"playbook": "rfp"})).json()["playbook"] == "rfp"
    assert (await c.patch("/api/bids/ulster/documents/1", json={"confirmed": False})).json()["confirmed"] is False


async def test_a_patch_that_is_not_allowed_is_refused(c):
    await upload(c, "ulster", "deal.md", NOTES)
    await upload(c, "ulster", "other.md", b"# Other\n\nA point.\n")
    assert (await c.patch("/api/bids/ulster/documents/9", json={"confirmed": True})).status_code == 404
    bad = await c.patch("/api/bids/ulster/documents/1", json={"issue_date": "08/01/2026"})
    assert bad.status_code == 400 and "YYYY-MM-DD" in bad.json()["detail"]
    assert (await c.patch("/api/bids/ulster/documents/1", json={"playbook": "nope"})).status_code == 400
    for field in ("playbook", "doc_id", "confirmed", "speakers", "speakers_confirmed"):
        r = await c.patch("/api/bids/ulster/documents/1", json={field: None})
        assert r.status_code == 400 and r.json()["detail"] == f"{field} must not be null", field
    assert (await c.patch("/api/bids/ulster/documents/1", json={"colour": "red"})).status_code == 400  # not a field
    assert (await c.patch("/api/bids/ulster/documents/1", json={"doc_id": "other"})).status_code == 400  # taken by document 2
    assert (await c.patch("/api/bids/ulster/documents/x", json={})).status_code == 400  # not a number
    d = (await c.get("/api/bids/ulster")).json()["documents"][0]
    assert (d["doc_id"], d["playbook"], d["issue_date"]) == ("deal", "deal-notes", "2026-08-14")  # nothing refused changed it


async def test_delete_a_document(c, root):
    await upload(c, "ulster", "deal.md", NOTES)
    path = next((root / "_bids" / "ulster" / "files").glob("1_*"))
    assert (await c.delete("/api/bids/ulster/documents/1")).json() == {"ok": True}
    assert not path.exists() and (await c.get("/api/bids/ulster")).json()["documents"] == []
    assert (await c.delete("/api/bids/ulster/documents/1")).status_code == 404
    assert (await c.delete("/api/bids/ulster/documents/0")).status_code == 404
    assert (await c.delete("/api/bids/ulster/documents/x")).status_code == 400


async def test_an_extracted_document_cannot_be_removed(tmp_path, root):
    bid_with_pdf(tmp_path)  # document 1 has a result
    async with client(make_app(root)) as c:
        r = await c.delete("/api/bids/b1/documents/1")
        assert r.status_code == 400 and r.json()["detail"] == "an extracted document cannot be removed"
        assert len((await c.get("/api/bids/b1")).json()["documents"]) == 1


# --- the lines of a call --------------------------------------------------------------------


async def test_the_lines_of_a_call_come_with_who_speaks_them(c):
    await upload(c, "ulster", "call.json", CALL)
    await upload(c, "ulster", "deal.md", NOTES)
    r = await c.get("/api/bids/ulster/documents/1/lines")
    assert r.status_code == 200
    got = r.json()
    # the header lines of the call (its title, its parties) are units no one speaks
    assert got["total"] == 7 and len(got["lines"]) == 7 and all(x["id"] for x in got["lines"])
    assert [(x["speaker"], x["text"]) for x in got["lines"] if x["text"][0] in "TW"] == [
        ("Dana Pike", "The budget is fixed at 90,000 dollars."), ("Tom Okafor", "We plan a discount on the budget.")]
    assert got["lines"][0]["speaker"] == ""
    assert set(got["lines"][0]) == {"id", "text", "speaker"}
    short = (await c.get("/api/bids/ulster/documents/1/lines", params={"limit": 1})).json()
    assert len(short["lines"]) == 1 and short["total"] == 7


async def test_the_lines_are_refused_for_what_is_not_a_call(c):
    await upload(c, "ulster", "call.json", CALL)
    await upload(c, "ulster", "deal.md", NOTES)
    r = await c.get("/api/bids/ulster/documents/2/lines")
    assert r.status_code == 400 and r.json()["detail"] == "only a call transcript has lines with speakers"
    assert (await c.get("/api/bids/ulster/documents/9/lines")).status_code == 404
    assert (await c.get("/api/bids/nope/documents/1/lines")).status_code == 404
    for limit in (0, -1, 5001, "x"):
        r = await c.get("/api/bids/ulster/documents/1/lines", params={"limit": limit})
        assert r.status_code == 400 and r.json()["detail"].startswith("invalid request"), limit
    assert (await c.get("/api/bids/ulster/documents/1/lines", params={"limit": 5000})).status_code == 200


async def test_the_lines_of_a_call_whose_speakers_are_not_read_have_no_speaker(keyless):
    await upload(keyless, "ulster", "call.json", CALL)
    assert (await keyless.patch("/api/bids/ulster/documents/1", json={"playbook": "call-transcript"})).json()["voices"] is None
    got = (await keyless.get("/api/bids/ulster/documents/1/lines")).json()
    assert got["total"] == 7 and {x["speaker"] for x in got["lines"]} == {""}


# --- speakers -------------------------------------------------------------------------------


async def test_the_team_list_proposes_speakers_until_they_are_confirmed(c):
    doc = (await upload(c, "ulster", "call.json", CALL)).json()
    assert doc["playbook"] == "call-transcript" and [(s["name"], s["proposed"], s["side"]) for s in doc["speakers"]] == [
        ("Dana Pike", "buyer", ""), ("Tom Okafor", "ours", "")]  # the model read the call's own affiliation
    await c.patch("/api/bids/ulster", json={"team": [{"name": "Dana Pike"}]})
    [d] = (await c.get("/api/bids/ulster")).json()["documents"]
    assert {s["name"]: (s["proposed"], s["why"]) for s in d["speakers"]}["Dana Pike"] == ("ours", "team list")
    await c.patch("/api/bids/ulster/documents/1", json={"speakers": [{"name": "Dana Pike", "side": "buyer"}, {"name": "Tom Okafor", "side": "ours"}],
                                                        "speakers_confirmed": True})
    await c.patch("/api/bids/ulster", json={"team": []})
    [d] = (await c.get("/api/bids/ulster")).json()["documents"]
    assert {s["name"]: s["proposed"] for s in d["speakers"]}["Dana Pike"] == "ours" and d["speakers_confirmed"]  # confirmed: not touched


async def test_a_speaker_gets_the_side_the_user_gives(c):
    await upload(c, "ulster", "call.json", CALL)
    r = await c.patch("/api/bids/ulster/documents/1", json={"speakers": [{"name": "Dana Pike", "side": "other"}]})
    assert r.status_code == 200 and {s["name"]: s["side"] for s in r.json()["speakers"]} == {"Dana Pike": "other", "Tom Okafor": ""}
    r = await c.patch("/api/bids/ulster/documents/1", json={"speakers": [{"name": "Dana Pike", "side": "other", "acts_for": "buyer"}]})
    assert {s["name"]: s["acts_for"] for s in r.json()["speakers"]}["Dana Pike"] == "buyer"
    r = await c.patch("/api/bids/ulster/documents/1", json={"speakers": [{"name": "Dana Pike", "side": "nowhere"}]})
    assert r.status_code == 400
    r = await c.patch("/api/bids/ulster/documents/1", json={"speakers": [{"name": "Nobody", "side": "ours"}]})
    assert r.status_code == 400


async def test_the_model_places_speakers_at_upload_and_again_on_request(root):
    seen = []

    def answer(req):
        seen.append(task_name(req))
        return "Dana Pike|OTHER|-|BUYER|advisor to the buyer\nTom Okafor|BUYER|-|-|odd\nEND|2\n"

    async with client(make_app(root, small=speaker_model(answer))) as c:
        await c.post("/api/bids", json={"name": "Ulster"})
        doc = (await upload(c, "ulster", "call.json", CALL)).json()
        assert seen == ["SPEAKERS"]
        assert {s["name"]: (s["proposed"], s["acts_for"]) for s in doc["speakers"]} == {"Dana Pike": ("other", "buyer"), "Tom Okafor": ("buyer", "")}
        assert doc["speakers"][0]["why"] == "model: advisor to the buyer" and "speakers_model" in doc
        assert (await upload(c, "ulster", "n.md", NOTES)).json()["speakers"] == [] and seen == ["SPEAKERS"]  # notes: no call
        assert doc["voices"] and set(doc["voices"].values()) == {"Dana Pike", "Tom Okafor"}
        again = await c.post("/api/bids/ulster/documents/1/speakers/suggest")
        assert again.status_code == 200 and seen == ["SPEAKERS", "SPEAKERS"]
        assert again.json()["no"] == 1 and again.json()["speakers"]
        r = await c.post("/api/bids/ulster/documents/2/speakers/suggest")  # not a transcript
        assert r.status_code == 400 and r.json()["detail"] == "only a call transcript has speakers"
        await c.patch("/api/bids/ulster/documents/1", json={"speakers": [{"name": "Dana Pike", "side": "other"}, {"name": "Tom Okafor", "side": "ours"}],
                                                            "speakers_confirmed": True})
        refused = await c.post("/api/bids/ulster/documents/1/speakers/suggest")
        assert refused.status_code == 400 and refused.json()["detail"] == "the speakers of this document are confirmed"
        assert seen == ["SPEAKERS", "SPEAKERS"]
        [d, _] = (await c.get("/api/bids/ulster")).json()["documents"]
        assert {s["name"]: s["side"] for s in d["speakers"]} == {"Dana Pike": "other", "Tom Okafor": "ours"}
        assert (await c.post("/api/bids/ulster/documents/9/speakers/suggest")).status_code == 404
        assert (await c.post("/api/bids/nope/documents/1/speakers/suggest")).status_code == 404


async def test_a_failed_speaker_call_leaves_the_rules_and_no_key_is_a_clear_error(root):
    boom = ScriptedClient(lambda r: small_model(r) if task_name(r) == "CLASSIFY" else RuntimeError("down"))  # it says what the file is only
    async with client(make_app(root, small=boom)) as c:
        await c.post("/api/bids", json={"name": "Ulster"})
        doc = (await upload(c, "ulster", "call.json", CALL)).json()
        assert doc["playbook"] == "call-transcript" and boom.requests and "speakers_model" not in doc and doc["voices"] is None and doc["speakers"] == []
        assert doc["missing"] == ["type not confirmed", "speakers not read yet"] or doc["missing"] == ["type not confirmed"]
        r = await c.post("/api/bids/ulster/documents/1/speakers/suggest")
        assert r.status_code == 400 and r.json()["detail"] == "the model gave no answer; try again"
    async with client(make_app(root, small=None)) as c:
        await c.post("/api/bids", json={"name": "Third"})
        await upload(c, "third", "call.json", CALL)
        r = await c.post("/api/bids/third/documents/1/speakers/suggest")
        assert r.status_code == 400 and r.json()["detail"] == "OPENAI_API_KEY is not set"


async def test_changing_a_note_to_a_call_places_its_speakers_once(root):
    seen = []
    async with client(make_app(root, small=speaker_model(lambda r: seen.append(1) or "Dana Pike|BUYER|-|-|the buyer\nEND|1\n"))) as c:
        await c.post("/api/bids", json={"name": "Ulster"})
        await upload(c, "ulster", "call.json", CALL)
        await c.patch("/api/bids/ulster/documents/1", json={"playbook": "deal-notes"})
        r = await c.patch("/api/bids/ulster/documents/1", json={"playbook": "call-transcript"})
        assert len(seen) == 1 and r.json()["speakers_model"]  # the first answer is kept: no second call


# --- labels ---------------------------------------------------------------------------------


async def test_a_document_has_a_label_the_user_may_change(c):
    doc = (await upload(c, "ulster", "deal.md", NOTES)).json()
    assert doc["label"] == "Deal notes"
    got = await c.patch("/api/bids/ulster/documents/1", json={"label": "Capture notes"})
    assert got.status_code == 200 and got.json()["label"] == "Capture notes"
    assert (await c.patch("/api/bids/ulster/documents/1", json={"label": " "})).status_code == 400
