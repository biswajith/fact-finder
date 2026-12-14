"""The buyer-questions export, the answer "Not a real conflict" and the section on each source (a scripted chat that must not be called)."""

import csv
import io

from apikit import client, create_app, make_services, settings_for
from chatkit import ScriptedChat
from docx import Document

from fact_extractor.bid.manifest import Bid
from fact_extractor.ledger import Ledger
from fact_extractor.store import Layout

BID = "/api/bids/b1"
OPTIONS = [{"label": "Use March 3", "text": "Bids due March 3", "changes": [{"op": "delete", "fact_id": "f_d3"}]},
           {"label": "Keep both", "text": "", "changes": []}]


def make_app(root, model=None):
    ledger = Ledger(Bid(Layout(root), "b1"))
    one = ledger.raise_conflict("Two due dates", "They differ.", ["f_d1", "f_d2"], options=OPTIONS, source="chat")
    two = ledger.raise_conflict("Support hours", "Unclear.", ["f_r1"], options=OPTIONS, source="chat")
    ask = len(one["options"]) - 1
    return create_app(settings_for(root, compose_effort=None), make_services(root, chat=model or ScriptedChat([], []))), one["id"], two["id"], ask


async def test_sources_carry_the_section_of_their_citation(root):
    app, one, _, _ = make_app(root)
    async with client(app) as c:
        got = next(x for x in (await c.get(f"{BID}/conflicts")).json() if x["id"] == one)
    assert [(s["fact_id"], s["page"], s["section"]) for s in got["sources"]] == [("f_d1", "1", "Schedule"), ("f_d2", "5", "Term")]


async def test_dismissed_closes_the_conflict_with_no_run_no_changes_and_reopen_undoes_it(root):
    model = ScriptedChat([], [])
    app, one, _, _ = make_app(root, model)
    async with client(app) as c:
        done = (await c.post(f"{BID}/conflicts/{one}/answer", json={"dismissed": True, "text": "Same date twice"})).json()
        assert done["status"] == "resolved" and done["run"] is None and done["picks"] == []
        assert done["resolution"]["label"] == "Not a real conflict" and done["resolution"]["dismissed"] is True
        assert done["resolution"]["text"] == "Same date twice" and done["resolution"]["option"] is None
        assert [e["op"] for e in (await c.get(f"{BID}/changes")).json() if e["op"] != "raise"] == ["resolve"]  # no change entries
        again = await c.get(f"{BID}/conflicts")
        assert next(x for x in again.json() if x["id"] == one)["resolution"]["dismissed"] is True  # replayed from the log
        reopened = (await c.post(f"{BID}/conflicts/{one}/reopen")).json()
        assert reopened["status"] == "open" and reopened["resolution"] is None
    assert model.chat_calls == []


async def test_dismissed_needs_no_words_and_is_a_plain_answer_without_the_flag(root):
    app, one, two, _ = make_app(root)
    async with client(app) as c:
        done = (await c.post(f"{BID}/conflicts/{one}/answer", json={"dismissed": True})).json()
        assert done["status"] == "resolved" and done["resolution"]["text"] == ""
        plain = (await c.post(f"{BID}/conflicts/{two}/answer", json={"options": [1]})).json()
        assert "dismissed" not in plain["resolution"]


async def test_dismissed_with_options_is_a_400_and_writes_nothing(root):
    app, one, _, _ = make_app(root)
    async with client(app) as c:
        r = await c.post(f"{BID}/conflicts/{one}/answer", json={"dismissed": True, "options": [1]})
        assert r.status_code == 400 and r.json()["detail"] == '"Not a real conflict" takes no options: leave them out'
        assert not [e for e in (await c.get(f"{BID}/changes")).json() if e["op"] == "resolve"]


async def test_dismissed_with_words_starts_no_run_where_own_words_would(root):
    app, one, two, _ = make_app(root)
    async with client(app) as c:
        own = (await c.post(f"{BID}/conflicts/{two}/answer", json={"options": [1], "text": "Keep it."})).json()
        assert own["run"] is not None  # own words start the agent
        dismissed = (await c.post(f"{BID}/conflicts/{one}/answer", json={"dismissed": True, "text": "Keep it."})).json()
        assert dismissed["run"] is None


async def test_the_export_lists_open_asked_conflicts_as_csv_and_docx(root):
    app, one, two, ask = make_app(root)
    async with client(app) as c:
        await c.post(f"{BID}/conflicts/{one}/answer", json={"options": [ask], "text": "Which due date applies?"})
        await c.post(f"{BID}/conflicts/{two}/answer", json={"options": [ask]})
        r = await c.get(f"{BID}/conflicts/buyer-questions?format=csv")
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
        assert r.headers["content-disposition"] == 'attachment; filename="b1 buyer questions.csv"'
        rows = list(csv.reader(io.StringIO(r.content.decode("utf-8"))))
        assert rows[0] == ["No.", "Document", "Section", "Page", "Question"]
        assert [(x[0], x[2], x[3], x[4]) for x in rows[1:]] == [("1", "Schedule; Term", "1; 5", "Which due date applies?"),
                                                                ("2", "S", "3", "Support hours")]
        d = await c.get(f"{BID}/conflicts/buyer-questions")  # docx by default
        assert d.headers["content-type"] == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        assert d.headers["content-disposition"] == 'attachment; filename="b1 buyer questions.docx"'
        doc = Document(io.BytesIO(d.content))
        assert doc.paragraphs[0].text == "Questions for the buyer" and doc.paragraphs[1].text.startswith("b1")  # no bid name given: the id
        [table] = doc.tables
        assert [[c.text for c in r.cells] for r in table.rows][1][4] == "Which due date applies?" and len(table.rows) == 3


async def test_no_asked_conflicts_still_gives_a_header_only_file_and_a_bad_format_is_a_400(root):
    app, *_ = make_app(root)
    async with client(app) as c:
        r = await c.get(f"{BID}/conflicts/buyer-questions?format=csv")
        assert r.content.decode("utf-8").strip() == "No.,Document,Section,Page,Question"
        [table] = Document(io.BytesIO((await c.get(f"{BID}/conflicts/buyer-questions?format=docx")).content)).tables
        assert len(table.rows) == 1
        bad = await c.get(f"{BID}/conflicts/buyer-questions?format=pdf")
        assert bad.status_code == 400 and bad.json()["detail"] == 'format must be "docx" or "csv"'
