"""Build the phase 3 mocks (pictures and tables shown in the app) from shared pieces.

    python3 docs/mocks/pictures/make.py          # writes the five .html pages next to this file

Real data: Durham's scope diagram (p4.f1) and its pic-3 reading, the page 4 sentences, Table 2 (User Counts) over
pages 7 and 8, the Meter to Cash fact, and the Buyer information rows of the golden Durham bid. Made up for the mock:
the fact read from the diagram (Durham has not been extracted with pictures yet) and the chat answer.
"""

from pathlib import Path

HERE = Path(__file__).parent

READING = [
    "Strategy & Governance contains City Strategy; Department Strategy; Business Planning; Continuous Improvement",
    "Suppliers", "Inputs", "Operating Mega Processes",
    "1. Record to Report (Financial Management)", "2. Procure to Pay (Procurement)", "3. Acquire to Dispose (Asset Management)",
    "4. Hire to Retire (HR Management)", "5. Plan to Perform (Budget &amp; Forecast *)", "6. Meter to Cash (Utility Billing)",
    "7. Project Management", "Customers", "Outputs",
    "Supporting contains IT; Disaster Recovery; Risk Mgmt.; Data Gov.; Document Mgmt.; Records Mgmt.; Land Mgmt.; Org Council; Facilities Mgmt.",
    "Suppliers send Inputs to Operating Mega Processes", "Operating Mega Processes send Outputs to Customers",
]
TABLE2 = [  # (unit, module/function, users, limited users)
    ("p7.t2r1", "Record to Report (Finance &amp; Accounting Mgmt)", "35", "247"),
    ("p7.t2r2", "Procure to Pay (Purchasing Mgmt)", "13", "353"),
    ("p7.t2r3", "Acquire to dispose (Asset Mgmt)", "62", "17"),
    ("p7.t2r4", "HR – Core (Employee record, position management, benefits)", "100", "2900"),
    ("p7.t2r5", "HR – Talent Mgmt (Recruiting, onboarding, perform, L&amp;D)", "3000", "120"),
    ("p7.t2r6", "HR- Workforce Mgmt – Employee record, position management, benefits)", "3000", ""),
    ("p8.t1r1", "Plan to Perform (Budget &amp; forecast Mgmt)", "164", "105"),
    ("p8.t1r2", "Meter to Cash (Utility Billing / CIS)", "40", "50"),
]


def page(title: str, nav_on: str, body: str, *, mock_note: str, chat: str = "") -> str:
    items = [("Overview", ""), ("Facts", "481"), ("Conflicts", "18"), ("Values", "58"), ("Changes", "4"), ("Documents", "")]
    nav = "".join(f'<a class="{"on" if n == nav_on else ""}">{n}<small>{c}</small></a>' for n, c in items)
    main = f'<div class="main"><p class="note">Mock for approval: {mock_note}</p>{body}</div>'
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{title}</title>
<link rel="stylesheet" href="mock.css"></head><body>
<div class="header"><div class="logo">R</div><span class="brand">RFP Facts</span><span class="bidpick">Durham ⌄</span><span class="mockflag">MOCK</span></div>
<div class="layout"><nav class="nav"><h2>Durham</h2><p class="sub">No customer set</p>{nav}</nav>
{f'<div class="withchat" style="flex:1">{main}{chat}</div>' if chat else main}</div></body></html>"""


def lines(hit: range | None = None, numbered: bool = True) -> str:
    out = []
    for n, text in enumerate(READING, start=1):
        cls = "hit" if hit and n in hit else ""
        num = f"<span>p4.f1.{n}</span>" if numbered else ""
        out.append(f'<li class="{cls}">{num}{text}</li>')
    return f'<ol class="lines">{"".join(out)}</ol>'


def table2(hit: str = "", *, ids: bool = True) -> str:
    head = '<tr>' + ('<th>Unit</th>' if ids else '') + '<th>Module/Function</th><th class="n">Users</th><th class="n">Limited users</th></tr>'
    rows = []
    for uid, name, users, limited in TABLE2:
        if uid == "p8.t1r1":
            rows.append(f'<tr class="page"><td colspan="{4 if ids else 3}">continued on page 8</td></tr>')
        cells = (f'<td class="muted">{uid}</td>' if ids else "") + f"<td>{name}</td><td class='n'>{users}</td><td class='n'>{limited}</td>"
        rows.append(f'<tr class="{"hit" if uid == hit else ""}">{cells}</tr>')
    return f'<table class="grid">{head}{"".join(rows)}</table>'


ANN_PICTURE = """<div class="ann"><b>What this screen proposes</b><ol>
<li>A fact read from a picture says so on its citation (<span class="tag read">read from a picture</span>) and its quote has a different bar, so it is never taken for the RFP's own words.</li>
<li>Under the citations, <b>the picture itself</b>, with the model's reading beside it and the lines this fact uses marked. A reader checks the reading against the picture in one look.</li>
<li>Works for Word documents too, which have no page image today: the picture comes from the stored file (<code>GET …/documents/{no}/pictures/{unit}.png</code>, new).</li>
<li>The page image (as today) stays below, with the whole picture's box marked.</li></ol></div>"""

ANN_TABLE = """<div class="ann"><b>What this screen proposes</b><ol>
<li>A fact from a table row shows <b>the whole table</b> it belongs to, with its row marked: the other modules' users are what make 40 mean something.</li>
<li>A table continued over a page break is shown as one table (the reader already joins its header across pages).</li>
<li>Every cell is the document's own text: nothing here is the model's. Open when the table has up to 12 rows, folded (with "Show the whole table") above that.</li></ol></div>"""


def fact_from_picture() -> str:
    body = f"""<div class="panel">
<a class="back">‹ Back to the facts</a>
<p class="cat">Buyer information</p><span class="lvl">L1</span>
<p class="facttext">The ERP scope is the City's operating model: seven operating mega processes, from Record to Report to Project Management.</p>
<div class="btns"><span class="btn">Edit text</span><span class="btn" style="border-color:#d7373f;color:#d7373f">Delete</span><span class="btn dark">Ask in chat</span></div>
<h3>Where it comes from</h3>
<div class="cite"><span class="lvl">L1</span><b>RFP</b><span class="where">page 4, 1.1. Purpose</span></div>
<div class="quote">It plays a crucial role in defining the boundaries and scope of the system, as well as determining which mega-processes (represented by the grey bars in the middle) will receive implementation support.</div>
<div class="cite"><span class="lvl">L1</span><b>RFP</b><span class="where">page 4, 1.1. Purpose · the diagram, lines 5 to 11</span><span class="tag read">read from a picture</span></div>
<div class="quote read">1. Record to Report (Financial Management) · 2. Procure to Pay (Procurement) · 3. Acquire to Dispose (Asset Management) · 4. Hire to Retire (HR Management) · 5. Plan to Perform (Budget &amp; Forecast *) · 6. Meter to Cash (Utility Billing) · 7. Project Management</div>
<div class="exhibit"><div class="cap"><b>The picture</b><span class="muted">RFP, page 4 · diagram · p4.f1</span><a class="right">Open full size</a></div>
<div class="split"><div><img src="img/durham-p4-f1.png" alt="The City's operating model diagram"></div>
<div><div class="muted" style="padding:10px 12px 0">What the model read (16 lines). Marked: the lines this fact uses.</div>{lines(range(5, 12))}</div></div></div>
<p class="muted">The reading is the model's words, not the RFP's. Check it against the picture before you rely on it.</p>
<h3>Page image</h3><p class="muted">As today: page 4, with the picture's box marked.</p>
{ANN_PICTURE}</div>"""
    return page("Fact read from a picture", "Facts", body, mock_note="a fact read from a picture. The picture and its reading are real (Durham p4, pic-3); the fact is made up, since Durham has not been extracted with pictures yet.")


def fact_from_table() -> str:
    body = f"""<div class="panel">
<a class="back">‹ Back to the facts</a>
<p class="cat">Buyer information</p><span class="lvl">L1</span>
<p class="facttext">Module/Function: Meter to Cash (Utility Billing / CIS) | Users: 40 | Limited users: 50</p>
<div class="btns"><span class="btn">Edit text</span><span class="btn" style="border-color:#d7373f;color:#d7373f">Delete</span><span class="btn dark">Ask in chat</span></div>
<h3>Where it comes from</h3>
<div class="cite"><span class="lvl">L1</span><b>RFP</b><span class="where">page 8, 2.5. Expected Users · row 2 of Table 2</span><span class="tag table">table row</span></div>
<div class="quote">Module/Function: Meter to Cash (Utility Billing / CIS) | Users: 40 | Limited users: 50</div>
<div class="exhibit"><div class="cap"><b>The whole table</b><span class="muted">Table 2: User Counts · pages 7 and 8 · 8 rows</span><a class="right">Hide</a></div>{table2("p8.t1r2")}</div>
<p class="muted">The rows are the document's own cells.</p>
<h3>Page image</h3><p class="muted">As today: page 8, with the row marked.</p>
{ANN_TABLE}</div>"""
    return page("Fact from a table row", "Facts", body, mock_note="a fact from a table row (real: the Meter to Cash fact of the golden Durham bid, and Table 2 as the reader cuts it).")


def overview() -> str:
    body = f"""<h1 style="font-size:24px;margin:0 0 4px">Overview</h1><p class="muted" style="margin:0 0 16px;font-size:14px">What the documents say, in the order a bid manager needs it.</p>
<div class="cards"><div class="card"><h2>Buyer information<a>Show the facts (24)</a></h2>
<div class="row"><b>What they are buying</b><div>The City seeks an implementation partner to deploy and integrate Oracle ERP, HCM with payroll, EPM, and Oracle Utilities Customer Cloud Service for water billing. <span class="p">p. 4; 1</span>
<div class="thumb"><img src="img/durham-p4-f1.png" alt="Operating model diagram"><div><b>From the RFP, page 4</b><br>Diagram: the operating model, seven mega processes in scope.<br><span class="tag read">read from a picture</span><br><a>Open</a> · <a>Its facts</a></div></div></div></div>
<div class="row"><b>Scale</b><div>Tables 2 and 3 provide expected users by module and employee count. Meter to Cash has 40 users and 50 limited users; total employees: 2,903. Durham has about 95,000 customer accounts for utility billing. <span class="p">p. 7; 8</span><span class="muted"> (row text shortened for the mock)</span>
<div class="exhibit" style="max-width:720px"><div class="cap"><b>Table 2: User Counts</b><span class="muted">RFP, pages 7 and 8 · 8 rows</span><a class="right">Hide</a></div>{table2(ids=False)}</div>
<a>Show Table 3: Employee Count (4 rows)</a></div></div>
<div class="row"><b>Contacts</b><div>Ahmed Ebrahim, Info-Tech, aebrahim@infotech.com. <span class="p">p. 12</span></div></div>
</div></div>
<div class="ann" style="max-width:1160px"><b>What this screen proposes</b><ol>
<li>A row that cites a fact read from a picture shows that picture under it, small, with where it is from. No model call decides it: the row's cited facts do.</li>
<li>A row that cites two or more rows of one table shows that table. The first one is open; any other is a link ("Show Table 3"), so a card does not grow into a page.</li>
<li>Logos and seals are never shown: the reading set them aside.</li></ol></div>"""
    return page("Overview with a picture and a table", "Overview", body, mock_note="the Buyer information card. The row texts are the golden Durham bid's; the picture under the first row assumes a fact read from the diagram.")


def chat() -> str:
    facts = """<div class="panel" style="opacity:.55;max-width:none"><p class="cat">Facts</p><p class="muted">The facts list, as today.</p></div>"""
    dock = f"""<aside class="chat"><div class="top">Chat</div><div class="msgs">
<div class="you">What is in scope for the ERP implementation?</div>
<div class="bot"><p>The RFP scopes the work by the City's operating model <span class="chip">d1:p4.12</span>: seven operating mega processes, from Record to Report to Project Management <span class="chip read">d1:p4.f1.5–11</span>, with supporting functions such as IT and Disaster Recovery around them <span class="chip read">d1:p4.f1.14</span>.</p>
<div class="snip"><div class="cap"><b>RFP, page 4</b> · diagram · <span class="tag read">read from a picture</span><a style="margin-left:auto">Open</a></div><img src="img/durham-p4-f1.png" alt="Operating model diagram"></div>
<p>Meter to Cash (utility billing) is one of the seven; the RFP lists 40 users and 50 limited users for it <span class="chip">d1:p8.t1r2</span>.</p>
<div class="snip"><div class="cap"><b>RFP, Table 2: User Counts</b> · <span class="tag table">table</span><a style="margin-left:auto">Show the whole table</a></div></div></div>
<div class="ann" style="margin-top:4px"><b>Proposed</b><ol><li>When an answer cites a picture's lines, the picture is shown under that paragraph, once.</li>
<li>A cited table row gives a link to the whole table, not the table itself: the dock is narrow.</li></ol></div>
</div><div class="input"><div>Ask about this bid…</div></div></aside>"""
    return page("Chat citing a picture", "Facts", facts, mock_note="the chat dock. The question and answer are made up; the picture, its line IDs and the table row are real.", chat=dock)


def documents() -> str:
    body = f"""<div class="panel" style="max-width:1000px">
<a class="back">‹ Documents</a>
<h2 style="margin:6px 0 2px">RFP24 0031 for Oracle ERP Implementation Partner - Addendum 1.pdf</h2>
<p class="muted">RFP · 23 pages · 590 units, 16 of them read off its pictures</p>
<h3>Pictures (2)</h3>
<p class="muted" style="margin-top:0">What the model read off each picture of this document. Each line can become a fact; a picture with no information is set aside.</p>
<div class="pic"><img src="img/durham-p4-f1.png" alt="Operating model diagram"><div>
<h4>Page 4 · diagram <span class="tag read">16 lines</span><span class="muted" style="margin-left:auto">p4.f1 · read once, reading pic-3</span></h4>
<p class="muted" style="margin:0">After: "The Operating Model, as depicted in the figure below, serves as a strategic framework…"</p>{lines(numbered=True)}</div></div>
<div class="pic small"><img src="img/durham-p1-f1.png" alt="City of Durham logo"><div><h4>Page 1 · logo or decoration <span class="tag set">set aside</span><span class="muted" style="margin-left:auto">p1.f1</span></h4><p class="muted" style="margin:0">City of Durham logo. No lines: it carries no information.</p></div></div>
<h3>When a picture is not read</h3>
<div class="pic small"><div class="empty">EMF</div><div><h4>Page 12 · not read <span class="tag warn">not read</span></h4><p class="muted" style="margin:0">The picture is an EMF drawing, which no model takes. Its place is kept as "(picture)". Example of the state; this RFP has none.</p></div></div>
<div class="ann"><b>What this screen proposes</b><ol>
<li>A <b>Pictures</b> section on a document's page: each picture beside what the model read, so a misread (like the joined "IT Disaster Recovery" of the first reading) is easy to spot.</li>
<li>No "Read again" button in this phase: a reading is changed by a new reading version, for every picture at once.</li>
<li>Set-aside pictures are listed small, so nothing disappears silently.</li></ol></div></div>"""
    return page("Pictures of a document", "Documents", body, mock_note="a document's pictures. All real: Durham's two pictures and their pic-3 readings.")


def chat_summary() -> str:
    facts = """<div class="panel" style="opacity:.55;max-width:none"><p class="cat">Overview</p><p class="muted">The page, as today.</p></div>"""
    dock = f"""<aside class="chat wide"><div class="top">Chat <span class="muted" style="font-weight:400">· widened (it resizes from 340 to 960 px)</span></div><div class="msgs">
<div class="you">Summarise the RFP for the bid team.</div>
<div class="bot sum"><h3>RFP #24-0031: Oracle ERP implementation partner, City of Durham</h3>
<h4>What the City is buying</h4>
<p>An implementation partner for Oracle ERP, HCM with payroll, EPM and Oracle Utilities billing, scoped by the City's operating model: seven mega processes are in scope, from Record to Report to Project Management <span class="chip">d1:p4.12</span> <span class="chip read">d1:p4.f1.5–11</span>.</p>
<div class="snip"><div class="cap"><b>RFP, page 4</b> · diagram · <span class="tag read">read from a picture</span><a style="margin-left:auto">Open</a></div><img src="img/durham-p4-f1.png" alt="Operating model diagram"></div>
<h4>Who will use it</h4>
<p>HR Talent and HR Workforce management are the largest modules, at 3,000 users each; Meter to Cash, the billing system, has 40 users and 50 limited users <span class="chip">d1:p7.t2r5</span> <span class="chip">d1:p7.t2r6</span> <span class="chip">d1:p8.t1r2</span>. The City has 2,903 employees <span class="chip">d1:p8.t2r4</span>.</p>
<div class="snip"><div class="cap"><b>RFP, Table 2: User Counts</b> · pages 7 and 8 · <span class="tag table">table</span><a style="margin-left:auto">Open</a></div>{table2(ids=False)}</div>
<h4>Can we bid?</h4>
<p>Only an Oracle-approved partner in good standing, authorised in the United States to implement Oracle Fusion, may bid <span class="chip">d1:p13.4</span>. It must show similar-scope implementation experience from the last 5 years, including a comparable-size U.S. municipality and at least two municipalities of 100k–500k people; North Carolina experience is preferred, not required <span class="chip">d1:p16.2</span>.</p>
<h4>How and when to submit</h4>
<p>Proposals are due 2024-06-10 at 2 pm ET, by email to ubcfinance@durhamnc.gov, copying Ahmed Ebrahim at Info-Tech <span class="chip">d1:p8.t3r2</span> <span class="chip">d1:p12.3</span>. The sources disagree on the time: <a>1 open conflict</a>.</p>
<div class="foot"><span class="ok">✓ Checked</span><span>every figure is in the cited facts</span><span>1 comparison recomputed from Table 2</span><span><span class="tag read">read from a picture</span> section 1</span>
<span class="right"><a>Open as a page</a><a>Copy</a></span></div></div>
<div class="ann" style="margin-top:4px"><b>Proposed</b><ol>
<li>"Summarise …" (the RFP, a document, or a topic such as pricing) gives a summary in sections, each a short lead-in with its figures, and under it the picture or table that explains it better than prose. Built from the bid's facts, not from the raw document, so every figure goes through the same check as the Overview rows, and a comparison ("the largest", "the fewest") is recomputed from its table.</li>
<li>Pictures and tables come only from the cited facts' units: nothing is drawn or redrawn. A reading is marked as one.</li>
<li>In a summary the table is shown in the dock (it is the point of the section); in a short answer it stays a link (screen 4).</li>
<li>"Open as a page" shows the same summary full width, to read or copy into a bid document.</li></ol></div>
</div><div class="input"><div>Ask about this bid…</div></div></aside>"""
    return page("Chat summary with a picture and a table", "Overview", facts, chat=dock,
                mock_note="a summary in the chat. The question, the section wording and the chips' unit IDs for pages 12, 13 and 16 are made up; the figures, the picture, its reading and Table 2 are real.")


PAGES = {
    "1-fact-from-picture.html": fact_from_picture, "2-fact-from-table.html": fact_from_table, "3-overview.html": overview,
    "4-chat.html": chat, "5-document-pictures.html": documents, "6-chat-summary.html": chat_summary,
}

if __name__ == "__main__":
    for name, build in PAGES.items():
        (HERE / name).write_text(build(), encoding="utf-8")
        print(HERE / name)
