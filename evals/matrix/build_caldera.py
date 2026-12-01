"""Build evals/matrix/caldera.json from the definitions below. Quotes come from the stored units of bid caldera-2
(runs/_bids/caldera-2, not in git); every unit, block and target is checked. Run from the repo root with
OPENAI_API_KEY= (no model call): python evals/matrix/build_caldera.py && python evals/matrix/render.py caldera

The matrix is the buyer-facing one (decided 2026-12-01): only rows answered in the proposal. A row whose every place
is outside the proposal (submission, before-submission, acknowledge) is kept under `outside`, with its ID, so the scorer
can tell a row that should not be in the matrix from one that is wrong."""

import json
from pathlib import Path

from fact_extractor.bid.manifest import Bid
from fact_extractor.bid.stored import stored_of
from fact_extractor.store import Layout

BID = "caldera-2"
DOCS = {"rfp": 2, "workbook": 3}
bid = Bid(Layout(Path("runs")), BID)
UNITS = {k: stored_of(bid.layout, bid.document(n)).tagged().anchors for k, n in DOCS.items()}
DOC_IDS = {k: bid.document(n).doc_id for k, n in DOCS.items()}


def cite(at: str) -> dict:
    doc, uid = at.split(":")
    u = UNITS[doc][uid]  # KeyError = a wrong unit
    words = u.text.split()
    return {"at": at, "quote": " ".join(words[:8])}


# --- the outline ------------------------------------------------------------------------------
# id, label, title, limit (buyer's words), criteria, cite
OUTLINE = [
    ("V1.T1", "Volume 1, Tab 1", "Cover Letter", "2 pages; not counted in the page total", ["Compliance screen"], "rfp:p8.t1r1"),
    ("V1.T2", "Volume 1, Tab 2", "Table of Contents", "Not counted", [], "rfp:p8.t1r2"),
    ("V1.S1", "Volume 1, Section 1", "Executive Summary", "1,000 words; not counted in the page total (5.1 says two pages)",
     ["A (30)", "B (20)", "D (15)"], "rfp:p8.t1r3"),
    ("V1.S2", "Volume 1, Section 2", "Understanding and Proposed Solution", "8 pages", ["A (30)"], "rfp:p8.t1r4"),
    ("V1.S3", "Volume 1, Section 3", "AI Approach and Governance", "4 pages", ["B (20)"], "rfp:p8.t1r5"),
    ("V1.S4", "Volume 1, Section 4", "Security and Data Protection", "3 pages", ["C (10)"], "rfp:p8.t1r6"),
    ("V1.S5", "Volume 1, Section 5", "Implementation, Migration and Adoption", "4 pages", ["D (15)"], "rfp:p8.t1r7"),
    ("V1.S6", "Volume 1, Section 6", "Customer Evidence", "2 pages", ["E (5)"], "rfp:p8.t1r8"),
    ("V1.S7", "Volume 1, Section 7", "Exceptions and Assumptions", "No limit", ["Compliance screen"], "rfp:p8.t1r9"),
    ("V2.B", "Volume 2", "Attachment B, Price Proposal Form (Excel)", "", ["F (20)"], "rfp:p10.t1r2"),
    ("V2.A", "Volume 2", "Pricing assumptions (optional)", "One page", [], "rfp:p10.t1r3"),
    ("V3.A", "Volume 3", "Attachment A, Requirements Compliance Matrix (Excel)", "Comments of 50 words at most", ["Compliance screen"], "rfp:p10.t1r4"),
    ("V3.F", "Volume 3", "Forms: Attachment C, certificate of insurance, Attachment D redline, in that order", "", ["Compliance screen"], "rfp:p10.t1r5"),
]
COMBINED = [
    {"parts": ["V1.S2", "V1.S3", "V1.S4", "V1.S5", "V1.S6"], "limit": "20 pages", "cite": "rfp:p8.12"},
]
LIMIT_RULES = ["rfp:p8.11", "rfp:p8.13"]  # graphics and tables count; pages beyond a limit are removed

# --- the blocks -------------------------------------------------------------------------------
# doc, label, start units (any is right), kind, targets, target cite (None = judgement)
BLOCKS = [
    ("rfp", "Cover page", ["p1.1"], "background", [], None),
    ("rfp", "Confidentiality notice", ["p1.6"], "rules", ["acknowledge"], None),
    ("rfp", "Contents", ["p2.h1"], "background", [], None),
    ("rfp", "1.1 About Caldera Systems", ["p3.h1", "p3.h2"], "background", [], None),
    ("rfp", "1.2 Purpose of this RFP", ["p3.h3"], "background", [], None),
    ("rfp", "1.3 Single Point of Contact", ["p3.h4"], "rules", ["acknowledge"], None),
    ("rfp", "1.4 Schedule of Events", ["p3.h5"], "schedule", ["before-submission"], None),
    ("rfp", "1.5 RFP Documents", ["p3.h6"], "rules", ["acknowledge"], None),
    ("rfp", "2.1 Proposal Operations Today", ["p5.h1", "p5.h2"], "background", [], None),
    ("rfp", "2.2 Current Tool and Contract Timing", ["p5.h3"], "background", [], None),
    ("rfp", "3. Business Challenges and Desired Outcomes", ["p6.h1"], "instructions", ["V1.S2"], "rfp:p6.2"),
    ("rfp", "C-1 More responses without more people", ["p6.h2"], "scope", ["V1.S2"], "rfp:p8.t1r4"),
    ("rfp", "C-2 Content no one fully trusts", ["p6.h3"], "scope", ["V1.S2"], "rfp:p8.t1r4"),
    ("rfp", "C-3 Subject matter experts are our scarcest resource", ["p6.h4"], "scope", ["V1.S2"], "rfp:p8.t1r4"),
    ("rfp", "C-4 AI our Information Security team can approve", ["p6.h5"], "scope", ["V1.S2", "V1.S3"], "rfp:p8.t1r5"),
    ("rfp", "C-5 Proposals that read like they were written for the buyer", ["p6.h6"], "scope", ["V1.S2"], "rfp:p8.t1r4"),
    ("rfp", "4.1 Scope", ["p7.h1", "p7.h2"], "scope", ["V1.S2"], None),
    ("rfp", "4.2 Mandatory Requirements", ["p7.h3"], "scope", ["V1.T1", "V3.A"], "rfp:p7.4"),
    ("rfp", "4.3 Detailed Requirements", ["p7.h4"], "instructions", ["V3.A"], "rfp:p7.11"),
    ("rfp", "5.1 Organization", ["p8.h1", "p8.h2"], "instructions", ["whole:V1"], None),
    ("rfp", "5.2 Formatting Requirements", ["p8.h3"], "instructions", ["whole:V1"], "rfp:p8.5"),
    ("rfp", "5.3 Volume 1: Technical and Management Proposal", ["p8.h4"], "instructions", ["whole:V1"], None),
    ("rfp", "5.4 Content Rules", ["p8.h5"], "instructions", ["whole"], "rfp:p8.14"),
    ("rfp", "5.5 Cover Letter", ["p9.h1"], "instructions", ["V1.T1"], "rfp:p8.t1r1"),
    ("rfp", "5.6 Volume 2: Price Proposal", ["p9.h2"], "instructions", ["V2.B"], "rfp:p9.10"),
    ("rfp", "5.7 Volume 3: Compliance and Forms", ["p9.h3"], "instructions", ["V3.A", "V3.F"], "rfp:p9.16"),
    ("rfp", "6.1 Due Date", ["p10.h1", "p10.h2"], "instructions", ["submission"], None),
    ("rfp", "6.2 Sourcing Portal", ["p10.h3"], "instructions", ["submission"], None),
    ("rfp", "6.3 Files and Naming", ["p10.h4"], "instructions", ["submission"], None),
    ("rfp", "6.4 Nonconforming Proposals", ["p10.h5"], "rules", ["acknowledge"], None),
    ("rfp", "7.1 Process", ["p11.h1", "p11.h2"], "evaluation", [], None),
    ("rfp", "7.2 Written Evaluation Criteria", ["p11.h3"], "evaluation", [], None),
    ("rfp", "7.3 Scoring", ["p11.h4"], "evaluation", [], None),
    ("rfp", "8. General Terms", ["p12.h1"], "contract", ["acknowledge", "V1.S7"], "rfp:p8.t1r9"),
    ("rfp", "Attachment C. Proposer Certification Form", ["p13.h1"], "return form", ["V3.F"], "rfp:p10.t1r5"),
    ("workbook", "Instructions", ["p1.1"], "instructions", ["V2.B", "V3.A"], None),
    ("workbook", "Attachment A. Requirements Compliance Matrix", ["p2.1"], "buyer form", ["V3.A"], "rfp:p10.t1r4"),
    ("workbook", "Attachment B. Price Proposal Form", ["p4.1"], "return form", ["V2.B"], "rfp:p10.t1r2"),
    ("workbook", "Baseline", ["p5.1"], "background", [], None),
]

# --- the requirements ------------------------------------------------------------------------
# block, text, cites, priority, targets [(to, from)], extra {form_id, form_priority, note}
J = "judgement"
# Places outside the proposal. Rows that go only there are not in the buyer-facing matrix.
OUTSIDE = {
    "submission": "met by how the proposal is delivered, not by what it says",
    "before-submission": "an action before the due date, not part of the proposal",
    "acknowledge": "a rule the team must follow; nothing in the proposal answers it",
}
B = "block"
REQS = [
    ("Confidentiality notice", "Do not copy or share the RFP except with people who need it to prepare the proposal; treat all Caldera information as confidential.",
     ["rfp:p1.8", "rfp:p1.7", "rfp:p12.6"], "mandatory", [("acknowledge", B)], {}),
    ("1.2 Purpose of this RFP", "Explain how the solution and team would solve Caldera's specific problems, supported by evidence; general product literature scores poorly.",
     ["rfp:p3.10", "rfp:p3.11"], "mandatory", [("whole:V1", J)], {"note": "row in background"}),
    ("1.3 Single Point of Contact", "From issue to award, all communication about this RFP goes to the procurement contact, Grace Liu.",
     ["rfp:p3.12", "rfp:p3.14", "workbook:p1.13"], "mandatory", [("acknowledge", B)], {}),
    ("1.3 Single Point of Contact", "Contacting other Caldera employees about this RFP, including through existing relationships, may result in disqualification.",
     ["rfp:p3.13"], "mandatory", [("acknowledge", B)], {}),
    ("1.4 Schedule of Events", "Submit an intent to bid by October 27, 2026, 5:00 PM MT (needed for portal access and Attachment D).",
     ["rfp:p3.t1r2", "rfp:p10.5", "rfp:p3.21"], "", [("before-submission", B)], {}),
    ("1.4 Schedule of Events", "Submit written questions by October 29, 2026, 5:00 PM MT.",
     ["rfp:p3.t1r3"], "", [("before-submission", B)], {}),
    ("1.4 Schedule of Events", "If shortlisted, give a two-hour scripted demonstration using Caldera content, week of December 14, 2026.",
     ["rfp:p3.t1r7", "rfp:p11.6", "rfp:p11.7"], "", [("acknowledge", J)], {}),
    ("1.5 RFP Documents", "Report any conflict or ambiguity in writing before the question deadline.",
     ["rfp:p4.1"], "mandatory", [("before-submission", J)], {}),
    ("2.2 Current Tool and Contract Timing", "Plan for a parallel run of the old and new tools of no more than 90 days.",
     ["rfp:p5.6"], "", [("V1.S5", "rfp:p8.t1r7")], {"note": "row in background"}),
    ("3. Business Challenges and Desired Outcomes", "Use the challenge IDs C-1 to C-5 as subheadings in Section 2 of Volume 1.",
     ["rfp:p6.2", "rfp:p8.t1r4"], "mandatory", [("V1.S2", "rfp:p6.2")], {}),
    ("C-1 More responses without more people", "Outcome: first drafts of questionnaires from approved content in hours; the average security questionnaire from 9 business days to 4 or fewer within 12 months of go-live.",
     ["rfp:p6.6"], "", [("V1.S2", B)], {}),
    ("C-2 Content no one fully trusts", "Outcome: one governed library where every entry has an owner, a review date and an approval status, and stale or conflicting content is flagged before it reaches a response.",
     ["rfp:p6.10"], "", [("V1.S2", B)], {}),
    ("C-3 Subject matter experts are our scarcest resource", "Outcome: SMEs answer and approve content from Teams and Outlook, get only the questions the library cannot answer, and spend less time per response each quarter; they will not log into another application.",
     ["rfp:p6.16", "rfp:p6.14"], "", [("V1.S2", B)], {}),
    ("C-4 AI our Information Security team can approve", "CAS-AI-02 (a): every AI-generated statement can be traced to an approved source; every AI-generated answer shows its source content.",
     ["rfp:p6.19", "workbook:p2.t5r1"], "mandatory", [("V1.S3", "rfp:p8.t1r5"), ("V3.A", "workbook:p2.t5r1")], {"form_id": "R-12", "form_priority": "High"}),
    ("C-4 AI our Information Security team can approve", "CAS-AI-02 (b): a named person approves AI-generated content before it can be exported, submitted or leave Caldera.",
     ["rfp:p6.20", "workbook:p2.t5r2"], "mandatory", [("V1.S3", "rfp:p8.t1r5"), ("V3.A", "workbook:p2.t5r2")], {"form_id": "R-13", "form_priority": "High"}),
    ("C-4 AI our Information Security team can approve", "CAS-AI-02 (d): disclose every AI model provider and where prompts and outputs are processed.",
     ["rfp:p6.22", "workbook:p2.t5r4"], "mandatory", [("V1.S3", "rfp:p8.t1r5"), ("V3.A", "workbook:p2.t5r4")], {"form_id": "R-15", "form_priority": "High"}),
    ("C-4 AI our Information Security team can approve", "CAS-AI-02 (e): administrators can restrict or disable AI features by user role and by content collection.",
     ["rfp:p6.23", "workbook:p2.t5r3"], "mandatory", [("V1.S3", "rfp:p8.t1r5"), ("V3.A", "workbook:p2.t5r3")], {"form_id": "R-14", "form_priority": "High"}),
    ("C-4 AI our Information Security team can approve", "CAS-AI-02 (f): AI activity (prompt, sources, output, approver) is logged and exportable for audit.",
     ["rfp:p6.24", "workbook:p2.t5r5"], "mandatory", [("V1.S3", "rfp:p8.t1r5"), ("V3.A", "workbook:p2.t5r5")], {"form_id": "R-16", "form_priority": "High"}),
    ("C-4 AI our Information Security team can approve", "Outcome: a platform that meets CAS-AI-02 at go-live, with evidence Information Security can verify.",
     ["rfp:p6.27", "rfp:p3.7"], "", [("V1.S3", "rfp:p8.t1r5")], {}),
    ("C-5 Proposals that read like they were written for the buyer", "Outcome: narrative proposals and executive summaries built from each opportunity's context, with win themes applied consistently, and a measurable rise in competitive win rate within 18 months.",
     ["rfp:p6.31", "rfp:p6.30"], "", [("V1.S2", B)], {}),
    ("4.1 Scope", "Cover the in-scope work: RFP, RFI and questionnaire response; narrative proposals; content library; SME collaboration; AI drafting; Salesforce and Microsoft 365 integration; implementation, migration, training and support.",
     ["rfp:p7.1"], "", [("V1.S2", J)], {}),
    ("4.2 Mandatory Requirements", "M-1: the solution is delivered as software-as-a-service hosted in the United States.",
     ["rfp:p7.5", "workbook:p2.t1r1"], "mandatory", [("V1.T1", "rfp:p7.4"), ("V3.A", "rfp:p7.4"), ("V1.S4", "rfp:p8.t1r6")], {"form_id": "M-1", "form_priority": "Mandatory"}),
    ("4.2 Mandatory Requirements", "M-2: a current SOC 2 Type II report covering the proposed solution, with a report period ending within 12 months before the due date.",
     ["rfp:p7.6", "workbook:p2.t1r2"], "mandatory", [("V1.T1", "rfp:p7.4"), ("V3.A", "rfp:p7.4"), ("V1.S4", "rfp:p8.t1r6")], {"form_id": "M-2", "form_priority": "Mandatory"}),
    ("4.2 Mandatory Requirements", "M-3: single sign-on with Microsoft Entra ID using SAML 2.0 or OpenID Connect.",
     ["rfp:p7.7", "workbook:p2.t1r3"], "mandatory", [("V1.T1", "rfp:p7.4"), ("V3.A", "rfp:p7.4"), ("V1.S4", J)], {"form_id": "M-3", "form_priority": "Mandatory"}),
    ("4.2 Mandatory Requirements", "M-4 and CAS-AI-02 (c): Caldera data, prompts and outputs are not used to train or fine-tune any model used by other customers or model providers.",
     ["rfp:p7.8", "rfp:p6.21", "workbook:p2.t1r4"], "mandatory", [("V1.T1", "rfp:p7.4"), ("V3.A", "rfp:p7.4"), ("V1.S3", "rfp:p8.t1r5")], {"form_id": "M-4", "form_priority": "Mandatory"}),
    ("4.2 Mandatory Requirements", "M-5: production go-live by March 31, 2027.",
     ["rfp:p7.9", "rfp:p5.5", "rfp:p3.t1r10", "workbook:p2.t1r5", "workbook:p5.t1r13"], "mandatory", [("V1.T1", "rfp:p7.4"), ("V3.A", "rfp:p7.4"), ("V1.S5", "rfp:p8.t1r7"), ("V1.S1", "rfp:p8.t1r3")], {"form_id": "M-5", "form_priority": "Mandatory", "note": "also stated in background (2.2)"}),
    ("4.2 Mandatory Requirements", "Confirm each mandatory requirement, M-1 to M-5, in the cover letter and in Attachment A; a proposal that fails one is not evaluated further.",
     ["rfp:p7.4", "rfp:p7.3", "rfp:p9.6"], "mandatory", [("V1.T1", "rfp:p7.4"), ("V3.A", "rfp:p7.4")], {}),
    ("4.3 Detailed Requirements", "Explain in Volume 1 how the solution meets the requirements that matter most.",
     ["rfp:p7.13"], "", [("whole:V1", "rfp:p7.13")], {}),
    ("5.1 Organization", "Organize the proposal in three volumes and package it as in Section 6.",
     ["rfp:p8.1"], "mandatory", [("submission", J)], {}),
    ("5.1 Organization", "Begin Volume 1 with a two-page executive summary.",
     ["rfp:p8.2"], "mandatory", [("V1.S1", J)], {"note": "conflicts with the 1,000-word limit in 5.3"}),
    ("5.1 Organization", "Follow the section order and numbering of Section 5.3 exactly; evaluators will not search other sections for missing content.",
     ["rfp:p8.3", "rfp:p8.4"], "mandatory", [("whole:V1", J)], {}),
    ("5.2 Formatting Requirements", "US Letter pages with 1-inch margins.", ["rfp:p8.6"], "mandatory", [("whole:V1", B)], {}),
    ("5.2 Formatting Requirements", "Body text no smaller than 11 point; tables, graphics and captions no smaller than 9 point.", ["rfp:p8.7"], "mandatory", [("whole:V1", B)], {}),
    ("5.2 Formatting Requirements", "Single-spaced.", ["rfp:p8.8"], "mandatory", [("whole:V1", B)], {}),
    ("5.2 Formatting Requirements", "A footer on every page with the page number and \"Caldera RFP CS-2026-014 | [Proposer Name] | Confidential\".", ["rfp:p8.9"], "mandatory", [("whole:V1", B)], {}),
    ("5.2 Formatting Requirements", "Include a table of contents.", ["rfp:p8.10"], "mandatory", [("V1.T2", "rfp:p8.t1r2")], {}),
    ("5.3 Volume 1: Technical and Management Proposal", "Executive Summary: why Caldera should select the solution; how it addresses C-1 to C-5; how go-live by March 31, 2027 will be reached.",
     ["rfp:p8.t1r3"], "mandatory", [("V1.S1", "rfp:p8.t1r3")], {}),
    ("5.3 Volume 1: Technical and Management Proposal", "Section 2: address C-1 to C-5 in order, each with how the solution and services deliver the outcome and the evidence that they will.",
     ["rfp:p8.t1r4"], "mandatory", [("V1.S2", "rfp:p8.t1r4")], {}),
    ("5.3 Volume 1: Technical and Management Proposal", "Section 3: how the AI produces drafts and narrative content; accuracy and grounding; how each CAS-AI-02 control, (a) to (f), is met, in that order. A proposal that does not explain each control will not advance.",
     ["rfp:p8.t1r5", "rfp:p6.26"], "mandatory", [("V1.S3", "rfp:p8.t1r5")], {}),
    ("5.3 Volume 1: Technical and Management Proposal", "Section 4: hosting; certifications and attestations; encryption; access control; audit logging; all subcontractors and sub-processors, including AI model providers.",
     ["rfp:p8.t1r6"], "mandatory", [("V1.S4", "rfp:p8.t1r6")], {}),
    ("5.3 Volume 1: Technical and Management Proposal", "Section 5: plan and timeline to go-live; migration of about 6,800 entries with cleanup; parallel run; roles and Caldera's time commitment; training and SME adoption.",
     ["rfp:p8.t1r7"], "mandatory", [("V1.S5", "rfp:p8.t1r7")], {}),
    ("5.3 Volume 1: Technical and Management Proposal", "Section 6: three customer references, and up to two case studies of no more than 300 words each.",
     ["rfp:p8.t1r8"], "mandatory", [("V1.S6", "rfp:p8.t1r8")], {}),
    ("5.3 Volume 1: Technical and Management Proposal", "Section 7: every exception to the RFP or to Attachment D, and every assumption the proposal depends on; if there are no exceptions, say so.",
     ["rfp:p8.t1r9", "rfp:p9.23"], "mandatory", [("V1.S7", "rfp:p8.t1r9")], {}),
    ("5.4 Content Rules", "No pricing, discounts or cost information anywhere except Volume 2.", ["rfp:p8.16"], "mandatory", [("whole", "rfp:p8.14")], {}),
    ("5.4 Content Rules", "No marketing brochures, data sheets or links in place of an answer; evaluators will not follow hyperlinks.", ["rfp:p8.17", "rfp:p8.18"], "mandatory", [("whole", "rfp:p8.14")], {}),
    ("5.4 Content Rules", "For each certification, attestation or audit cited, name the standard, its scope, the auditor or body, and the date of the latest report or certificate.", ["rfp:p8.19"], "mandatory", [("whole", "rfp:p8.14")], {}),
    ("5.4 Content Rules", "Do not state or imply a certification not currently held.", ["rfp:p8.20"], "mandatory", [("whole", "rfp:p8.14")], {}),
    ("5.4 Content Rules", "Describe a certification in progress as in progress, with a target date.", ["rfp:p8.21"], "mandatory", [("whole", "rfp:p8.14")], {}),
    ("5.4 Content Rules", "State the source and basis of every quantitative claim about results; Caldera may ask for evidence.", ["rfp:p8.22", "rfp:p8.23"], "mandatory", [("whole", "rfp:p8.14")], {}),
    ("5.4 Content Rules", "Name every subcontractor and sub-processor that would handle Caldera data, including AI model providers, in Section 4.", ["rfp:p8.24"], "mandatory", [("V1.S4", "rfp:p8.24")], {}),
    ("5.4 Content Rules", "Customer references must be current customers that have used the proposed solution in production for at least 12 months.", ["rfp:p8.25"], "mandatory", [("V1.S6", J)], {}),
    ("5.4 Content Rules", "At least one reference should be in energy, utilities or industrial manufacturing.", ["rfp:p8.26"], "desirable", [("V1.S6", J)], {"note": "conflicts with R-27 (at least two)"}),
    ("5.4 Content Rules", "Write for a mixed panel from Proposal Operations, Sales, IT, Information Security and Finance.", ["rfp:p9.1"], "mandatory", [("whole", "rfp:p8.14")], {}),
    ("5.5 Cover Letter", "On the Proposer's letterhead, no longer than two pages, signed by an officer authorized to bind the Proposer.", ["rfp:p9.2"], "mandatory", [("V1.T1", B)], {}),
    ("5.5 Cover Letter", "Identify the RFP by number and title.", ["rfp:p9.4"], "mandatory", [("V1.T1", B)], {}),
    ("5.5 Cover Letter", "Acknowledge every addendum by number and date.", ["rfp:p9.5"], "mandatory", [("V1.T1", B)], {}),
    ("5.5 Cover Letter", "State that the proposal remains valid for 180 days after the due date.", ["rfp:p9.7"], "mandatory", [("V1.T1", B)], {}),
    ("5.5 Cover Letter", "Name a single point of contact with title, email address and phone number.", ["rfp:p9.8"], "mandatory", [("V1.T1", B)], {}),
    ("5.5 Cover Letter", "State whether generative AI tools were used to prepare the proposal and, if so, confirm a named person reviewed all content for accuracy.", ["rfp:p9.9"], "mandatory", [("V1.T1", B)], {}),
    ("5.6 Volume 2: Price Proposal", "Complete Attachment B in the workbook provided.", ["rfp:p9.10", "workbook:p1.5"], "mandatory", [("V2.B", B)], {}),
    ("5.6 Volume 2: Price Proposal", "Enter data only in the yellow cells; do not change the workbook's structure, formulas, line items or quantities; price against the Baseline quantities.",
     ["rfp:p9.11", "workbook:p1.8", "workbook:p1.6"], "mandatory", [("V2.B", B), ("V3.A", "workbook:p1.8")], {}),
    ("5.6 Volume 2: Price Proposal", "Add costs only in the rows marked for additional costs.", ["rfp:p9.12", "workbook:p1.10"], "mandatory", [("V2.B", B)], {}),
    ("5.6 Volume 2: Price Proposal", "Price in US dollars for a three-year term.", ["rfp:p9.13", "workbook:p1.10", "workbook:p4.2"], "mandatory", [("V2.B", B)], {}),
    ("5.6 Volume 2: Price Proposal", "A pricing assumptions document of no more than one page may be included.", ["rfp:p9.14"], "desirable", [("V2.A", "rfp:p10.t1r3")], {}),
    ("5.7 Volume 3: Compliance and Forms", "Complete Attachment A in the workbook provided, as instructed in Section 5.7.", ["rfp:p9.17", "rfp:p7.11", "workbook:p1.4"], "mandatory", [("V3.A", B)], {}),
    ("5.7 Volume 3: Compliance and Forms", "For each requirement in Attachment A, select a compliance response, enter the Volume 1 section that addresses it, and add a comment of no more than 50 words where needed.",
     ["rfp:p9.18", "workbook:p1.9", "workbook:p2.2"], "mandatory", [("V3.A", B)], {}),
    ("5.7 Volume 3: Compliance and Forms", "A \"Roadmap\" response must include the planned release quarter.", ["rfp:p9.19", "workbook:p1.9"], "mandatory", [("V3.A", B)], {}),
    ("5.7 Volume 3: Compliance and Forms", "A current certificate of insurance showing technology errors and omissions and cyber liability coverage of at least $5 million each.", ["rfp:p9.21"], "mandatory", [("V3.F", B)], {}),
    ("5.7 Volume 3: Compliance and Forms", "Any exceptions to Attachment D as a redline of Attachment D, with an explanation for each change.", ["rfp:p9.22"], "mandatory", [("V3.F", B), ("V1.S7", "rfp:p8.t1r9")], {}),
    ("6.1 Due Date", "Proposals must be received by 2:00 PM Mountain Time on November 20, 2026; late proposals are not accepted.",
     ["rfp:p10.1", "rfp:p3.t1r5", "rfp:p1.t1r1", "rfp:p10.3"], "mandatory", [("submission", B)], {}),
    ("6.2 Sourcing Portal", "Submit through Caldera's sourcing portal, event CS-2026-014, not by email.", ["rfp:p10.4", "rfp:p10.3"], "mandatory", [("submission", B)], {}),
    ("6.3 Files and Naming", "Submit exactly the five files listed, in the formats and with the names shown, the company name in place of [Proposer] and no spaces.",
     ["rfp:p10.6", "rfp:p10.t1r1", "rfp:p10.t1r2", "rfp:p10.t1r3", "rfp:p10.t1r4", "rfp:p10.t1r5", "workbook:p1.4", "workbook:p1.5"], "mandatory", [("submission", B)], {}),
    ("6.3 Files and Naming", "No compressed (.zip) files, password-protected files or scanned images of text.", ["rfp:p10.7"], "mandatory", [("submission", B)], {}),
    ("6.3 Files and Naming", "No file larger than 25 MB.", ["rfp:p10.8"], "mandatory", [("submission", B)], {}),
    ("8. General Terms", "Accept the general terms (costs of the proposal, Caldera's rights, governing law of Colorado; proposal statements become part of the contract), or list exceptions in Section 7.",
     ["rfp:p12.2", "rfp:p12.4", "rfp:p12.10", "rfp:p12.12"], "", [("acknowledge", B), ("V1.S7", "rfp:p8.t1r9")], {}),
    ("8. General Terms", "Contract on Caldera's Master SaaS Agreement (Attachment D), subject only to exceptions Caldera accepts.",
     ["rfp:p12.9"], "", [("V1.S7", "rfp:p8.t1r9"), ("V3.F", "rfp:p9.22")], {"note": "Attachment D is not in the bid; it is sent after the intent to bid"}),
    ("Attachment C. Proposer Certification Form", "Complete and sign Attachment C, listing the addenda received and any disclosures.",
     ["rfp:p13.h1", "rfp:p9.20", "rfp:p13.6", "rfp:p13.5"], "mandatory", [("V3.F", "rfp:p10.t1r5")], {}),
    ("Attachment B. Price Proposal Form", "Enter one annual increase cap for Years 2 and 3; it also applies to any renewal term.",
     ["workbook:p4.4", "workbook:p1.10", "workbook:p4.t4r4"], "mandatory", [("V2.B", B)], {}),
    ("Attachment B. Price Proposal Form", "T-1: prices remain valid for 180 days after the due date. Accept or comment.", ["workbook:p4.t4r2"], "", [("V2.B", "workbook:p4.t4r1")], {"form_id": "T-1"}),
    ("Attachment B. Price Proposal Form", "T-2: payment terms are net 60 days from receipt of a correct invoice. Accept or comment.", ["workbook:p4.t4r3"], "", [("V2.B", "workbook:p4.t4r1")], {"form_id": "T-2"}),
    ("Attachment B. Price Proposal Form", "T-3: the annual increase cap also applies to any renewal term. Accept or comment.", ["workbook:p4.t4r4"], "", [("V2.B", "workbook:p4.t4r1")], {"form_id": "T-3"}),
    ("Attachment B. Price Proposal Form", "T-4: Caldera may reduce SME contributor quantities by up to 20% at each anniversary without penalty. Accept or comment.", ["workbook:p4.t4r5"], "", [("V2.B", "workbook:p4.t4r1")], {"form_id": "T-4"}),
]

# Attachment A rows R-01 to R-30 not merged above: (form id, unit, Volume 1 section, from)
FORM_ROWS = [
    ("R-01", "p2.t2r1", "V1.S2", J), ("R-02", "p2.t2r2", "V1.S2", J), ("R-03", "p2.t2r3", "V1.S5", "rfp:p8.t1r7"),
    ("R-04", "p2.t2r4", "V1.S2", J), ("R-05", "p2.t3r1", "V1.S2", J), ("R-06", "p2.t3r2", "V1.S2", J),
    ("R-07", "p2.t3r3", "V1.S2", J), ("R-08", "p2.t3r4", "V1.S2", J), ("R-09", "p2.t4r1", "V1.S2", J),
    ("R-10", "p2.t4r2", "V1.S2", J), ("R-11", "p2.t4r3", "V1.S2", J), ("R-17", "p2.t5r6", "V1.S3", J),
    ("R-18", "p2.t6r1", "V1.S2", J), ("R-19", "p2.t6r2", "V1.S2", J), ("R-20", "p2.t6r3", "V1.S2", J),
    ("R-21", "p2.t7r1", "V1.S2", J), ("R-22", "p2.t7r2", "V1.S2", J), ("R-23", "p2.t7r3", "V1.S2", J),
    ("R-24", "p2.t8r1", "V1.S4", "rfp:p8.t1r6"), ("R-25", "p3.t1r1", "V1.S4", "rfp:p8.t1r6"), ("R-26", "p3.t1r2", "V1.S4", J),
    ("R-27", "p3.t2r1", "V1.S6", "rfp:p8.t1r8"), ("R-28", "p3.t2r2", "V1.S5", "rfp:p8.t1r7"), ("R-29", "p3.t2r3", "V1.S5", "rfp:p8.t1r7"),
    ("R-30", "p3.t2r4", "V1.S7", J),
]
FORM_NOTES = {"R-27": "conflicts with 5.4(f) (at least one)", "R-30": "out of scope by 4.1: take an exception in Section 7"}
MERGED_FORM_IDS = {"R-12", "R-13", "R-14", "R-15", "R-16", "M-1", "M-2", "M-3", "M-4", "M-5"}

CONFLICTS = [
    {"what": "Executive summary length: two pages (5.1) or 1,000 words (5.3).", "cites": ["rfp:p8.2", "rfp:p8.t1r3"]},
    {"what": "Energy or utility references: at least one, and \"should\" (5.4 f), or at least two (Attachment A R-27). Both documents are dated October 20, 2026, so the precedence rule (1.5) does not settle it.",
     "cites": ["rfp:p8.26", "workbook:p3.t2r1", "rfp:p3.23"]},
    {"what": "R-30 asks for scoring supplier submissions, which 4.1 puts out of scope.", "cites": ["workbook:p3.t2r4", "rfp:p7.2"]},
]

DECISIONS = [
    "The matrix is buyer-facing: only requirements answered in the proposal. Delivery, actions before the due date and conduct rules are kept under `outside` (user, 2026-12-01).",
    "Grain: one row per binding sentence and one per enumerated item, with repeats merged (user, 2026-12-01).",
    "The desired outcomes of C-1 to C-5 are rows, answered in Section 2, because criterion A scores them (user, 2026-12-01).",
    "Attachment A's R rows go to a Volume 1 section by topic, Section 2 by default, marked judgement (user, 2026-12-01).",
    "R-30 is answered in Attachment A and explained in Section 7 (user, 2026-12-01).",
    "Contract: two rows, accept the general terms or list exceptions, and contract on Attachment D (user, 2026-12-01).",
]

NOTES = [
    "A background block can hold a requirement: 2.2 states the go-live date and the 90-day parallel run. Kind sets the default, and a row can override it.",
    "Some binding sentences are answered by no part of the proposal: delivery (files, names, portal, due time), actions before the due date (intent to bid, questions) and conduct rules (contact, confidentiality). The matrix is buyer-facing, so they are kept under `outside`, not as rows; the scorer counts a matrix row for one of them as a wrong row.",
    "Most requirements are stated twice: M-1 to M-5 in 4.2 and in Attachment A, the CAS-AI-02 controls in C-4 and as R-12 to R-16, the workbook instructions in 5.6 and 5.7. The matrix must merge them across documents, keyed by form ID where there is one.",
    "Attachment A asks the bidder for the Volume 1 section of every row. For most R rows the RFP gives only the related challenge, so the section is a judgement (V1.S2 by default, by topic otherwise).",
    "Attachment B's Section 4 has its own header row (Term | Caldera position | Accept?), which the sheet reader takes as data. T-1 to T-4 are still read, but without their column names.",
    "Attachment D (the contract) is not in the bid; it is sent after the intent to bid. Contract rows point at it but cannot be shredded yet.",
]


def build() -> dict:
    ids = {o[0] for o in OUTLINE}
    targets_ok = ids | {"whole", "whole:V1", "submission", "before-submission", "acknowledge"}
    labels = {b[1] for b in BLOCKS}
    blocks = []
    for doc, label, starts, kind, targets, tcite in BLOCKS:
        assert all(t in targets_ok for t in targets), label
        blocks.append({"doc": doc, "label": label, "start": [cite(f"{doc}:{s}") for s in starts], "kind": kind,
                       "target": targets, "target_cite": cite(tcite) if tcite else None})
    rows = []

    def add(block, text, cites, priority, targets, extra):
        assert block in labels, block
        for to, frm in targets:
            assert to in targets_ok, (text, to)
            if frm not in (B, J):
                cite(frm)
        rows.append({"id": f"CAL-{len(rows) + 1:03d}", "block": block, "text": text, "cites": [cite(c) for c in cites],
                     "priority": priority, "targets": [{"to": t, "from": f} for t, f in targets], **extra})

    for r in REQS:
        add(*r)
    for fid, uid, sec, frm in FORM_ROWS:
        u = UNITS["workbook"][uid]
        assert f"Req ID: {fid} " in u.text + " ", fid
        req = u.text.split("Requirement: ", 1)[1].split(" | ")[0]
        prio = u.text.split("Priority: ", 1)[1].split(" | ")[0]
        extra = {"form_id": fid, "form_priority": prio}
        if fid in FORM_NOTES:
            extra["note"] = FORM_NOTES[fid]
        wording = "mandatory" if " must " in f" {req} " else ""
        add("Attachment A. Requirements Compliance Matrix", f"{fid}: {req}", [f"workbook:{uid}"], wording,
            [("V3.A", B), (sec, frm)], extra)
    # every Attachment A row is somewhere
    have = {r.get("form_id") for r in rows}
    form_ids = {u.text.split(" | ")[0].removeprefix("Req ID: ") for u in UNITS["workbook"].values() if u.text.startswith("Req ID: ")}
    assert form_ids <= have, form_ids - have
    assert MERGED_FORM_IDS <= have
    inside, outside = [], []
    for r in rows:
        keep = [t for t in r["targets"] if t["to"] not in OUTSIDE]
        if keep:
            inside.append({**r, "targets": keep})
        else:
            outside.append({**r, "why": OUTSIDE[r["targets"][0]["to"]]})
    for b in blocks:
        b["target"] = [t for t in b["target"] if t not in OUTSIDE]
    return {
        "rfp": "Caldera CS-2026-014", "bid": BID,
        "status": "draft by Claude, 2026-12-01; the user answered the judgement calls on 2026-12-01; rows not yet checked one by one",
        "documents": DOC_IDS,
        "outline": [{"id": i, "label": lab, "title": t, "limit": lim, "criteria": c, "cite": cite(ct)} for i, lab, t, lim, c, ct in OUTLINE],
        "combined": [{**c, "cite": cite(c["cite"])} for c in COMBINED],
        "limit_rules": [cite(c) for c in LIMIT_RULES],
        "blocks": blocks, "requirements": inside, "outside": outside,
        "conflicts": [{"what": c["what"], "cites": [cite(x) for x in c["cites"]]} for c in CONFLICTS],
        "decisions": DECISIONS,
        "notes": NOTES,
    }


if __name__ == "__main__":
    ref = build()
    out = Path("evals/matrix/caldera.json")
    out.write_text(json.dumps(ref, indent=1, ensure_ascii=False) + "\n")
    from collections import Counter
    print(len(ref["outline"]), "parts,", len(ref["blocks"]), "blocks,", len(ref["requirements"]), "requirements,",
          len(ref["conflicts"]), "conflicts")
    print(Counter(r["priority"] or "-" for r in ref["requirements"]))
    print(Counter(b["kind"] for b in ref["blocks"]))
