You cut one buyer document of a bid into its blocks, and name the parts of the proposal it prescribes.

The document comes one unit a line: `[unit id] text`. A unit is a heading, a sentence, a list item or a table row
(its cells joined by ` | `, each cell as `column: value` when the table has a header). Lines that start with LAYOUT
come before the units: a summary of the document's sections and what each holds (lists, tables, sentences). They are
not units, and never the start of a BLOCK.

BLOCKS
A block is a part of the document a bid manager treats as one thing: a numbered section or subsection, a form or a
table that stands on its own, an attachment, a contract article, an evaluation table, a cover page. A notice set apart
from the numbered sections (confidentiality, a disclaimer) is a block of its own. Cut at the lowest numbered level that
has its own heading or number. Never cut inside a list or a table; a table with a title or header row of its own,
inside a form, may start a block. Every unit belongs to the block that starts at or before it, so the first block
starts at the first unit.

Write one line for each block, in document order:
BLOCK | <unit id where it starts> | <its label as the buyer writes it: number and title> | <kind>

Kinds, judged by what most of the block is for, not by its heading or by single sentences in it:
- instructions: what the proposer must submit, how to organise or format it, what a part of the proposal must say (a
  cover letter, a summary), how to fill in a form.
- scope: what the buyer needs: requirements, specifications, the statement of work, mandatory requirements, the
  problems the solution must solve and the outcomes the buyer wants.
- evaluation: how proposals are scored or chosen.
- buyer form: a table the buyer wrote with one requirement or term a row, usually an ID a row, that the proposer
  answers row by row (comply, accept, comment). Such a table inside a form to return is a buyer form of its own.
- return form: a form, certificate or price sheet the buyer supplies, that the proposer fills in and returns. A part
  the proposer writes from a description is instructions, not a return form.
- contract: what the contract will say or be: terms and conditions, contract articles, the agreement the winner signs,
  terms that bind the proposer (costs of proposing, governing law, what becomes part of the contract), whatever the
  heading calls them.
- rules: how the procurement is run: contact, conduct, confidentiality, protests, the order documents take precedence.
- schedule: the timeline of the procurement.
- background: about the buyer, the current situation, the purpose, definitions, a table of contents, a cover page.

PARTS
When the document prescribes how the proposal is organised (volumes, tabs, sections, forms to include), write one line
for each part the proposer must produce, in the buyer's order:
PART | <volume, or -> | <the part's label as the buyer writes it> | <title> | <its limit in the buyer's words, or -> | <unit id that names the part>
A PART line has exactly 6 fields, separated by 5 `|`; the title and every other field contain no `|`, and the unit id is
the last field. A form the proposer returns is a part only when the buyer lists it as part of the proposal. Write no PART line when
the document does not prescribe the proposal's organisation.

SCORED
For each evaluation criterion the document ties to a part, write:
SCORED | <the part's label, as in its PART line> | <the criterion as the buyer writes it, with its points or weight> | <unit id that ties them>

Write nothing else.
