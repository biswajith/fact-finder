## SEARCH
Search the labelled text of the whole document. It matches each query's meaning as well as its words, so a fact worded otherwise is found: ask in plain words for what you need, one query per thing, rather than guessing how a document words it. Each hit is either a fact row (fact_id, category, the fact line, page, section, and flags or status when set; get_fact gives its source text) or a unit row: source text the extraction made no fact from (unit_id, its label: a category code, '=' continues the unit above, '-' is not a fact). votes appear only when the extraction's votes disagreed. Hits are ranked by the rare words of the query, and weak matches are left out, so put the distinctive words first and leave out words found everywhere (the buyer's name, 'requirements'). Give one query, or several in queries (up to 10, 6 hits each) to look up different things in one call; the filters apply to every query. A row already returned this turn comes back as its ID with sent_before. more says how many matches were not shown: when the answer may be among them, raise limit or filter by section. Section headings are searched too, and section (part of a heading, as a hit shows it) keeps only that section's rows: use it to read every row of the section that answers the question, such as all the terms under one heading. Optional filters: section, label (unit label), category, flag, status, edited (these four apply to facts). A hit is a point: a fact comes with the rest of its list or table when it is one row of one (list or same), the facts of other documents linked to it and how (linked), and any open conflict (conflicts); those facts are not repeated as hits. In a bid, source says which document a fact is from and, for a call, who was speaking. A fact that is an item of a list or a row of a table also says where (for example item 3 of 10 in a section) and, for a list item, gives the other items of its list (list_items: fact ID and short text, in list order, any category; more_list_items when the list is longer; an item already returned this turn is only its ID with sent_before): a list is answered from all its items, not from the one that matched. The contents page (the second message of the conversation) lists every section of every document with its pages and what it holds, such as a list of 10 items or a table of 7 rows: use it to find the section a question is about, whatever words the document uses for it. Naming a section (a part of its title, as the contents page shows it) returns that whole section in document order, whatever the query (limit then defaults to 50).

## GET_FACT
Get facts in full: text, flags, note, cited source text and section, their original values if changed. Give one fact_id, or several in fact_ids (up to 20) to read them in one call; empty fields are left out. Each fact also gives its point as search does: source (which document, and who was speaking on a call), the rest of its list or table (list or same), the facts of other documents linked to it and how (linked), and any open conflict (conflicts). The other facts of the section each fact is cited in come with it (same_section, nearest first in document order, `more` when some were left out): when a fact counts, names or points to items (a list, a table, numbered requirements, an attachment), read them there. A fact that is a list item or a table row also says where it sits (where) and gives the other items of its list (list_items, as search does).

## EDIT_FACT
Correct a fact the customer says is wrong: overwrite its text, category, flags or note. Keep everything in the text that the correction does not change. An edit whose text drops an amount, date or other figure the fact states is refused unless values_removed is true (only when the correction itself replaces or removes it). New information that does not make the fact wrong goes in add_fact, not here, unless the customer asks for it as a note on this fact. The extracted value is kept for undo.

## GET_VALUES
The current values of the bid, by key (thing.attribute): the dates, amounts, counts, durations, rates and limits the documents state, each settled to ONE current value from every fact that states it. A row gives the value, how it was settled (status: none when the sources agree; auto_resolved when a stronger source or a stated date chose; needs_review when a person must choose; tentative; decided when the bid team set it), what the other sources say (other_values) and the facts behind it (sources). Give query to find the keys about something, keys to read exact ones, or open: true for only the values a person must settle. With no argument it lists every key. Read here first when the question is what a value is; use search for requirements, rules and anything that is not one value.

## ABOUT
Every fact, from every document, that names one person, organisation, team, department, system, module, workstream, site or phase, also where it is named only in passing in a fact about something else; and under same_values the other facts that state a value one of those facts states (the same date, count or amount, from another source), which is where what follows from those facts usually is. Spellings of one name are joined (a first name, a surname, a short name of a firm). Give name. With no name it lists the names the facts mention, each with how many facts name it: use that for questions about who, and to find the spelling to look up. A row already returned this turn comes back as its ID with sent_before.

## SET_VALUE
Change the current value of a key, once, for every reading. kind: correction (the extraction read the value wrong), update (new information from the buyer or the team replaces it), decision (the customer chose between values the sources disagree on; only when they stated the choice in this conversation). The facts that state the key are not rewritten: they stay as records and show the current value next to their own. Use it instead of editing each fact when the changed thing is a value that has a key. new: true adds a key no fact carries yet (thing.attribute, lowercase words joined by hyphens) for new information that is one value.

## SUMMARISE
Write a summary in sections for the customer, from the bid's facts: the whole bid (no other argument), one document (doc_no), or a topic (fact_ids you found first with search or about). It plans the sections, checks every claim and figure against the facts and every highest/lowest/higher/lower comparison against its table, writes the text, and shows under a section the picture or table it comes from when that explains it better. It returns the summary's ID and its sections. Put the marker it returns on a line of its own in your reply; the customer sees the stored summary there, so do not repeat its sections. Use it only when the customer asks for a summary, an overview or a write-up.

## CHART
Draw a line, bar or Gantt chart for the customer from values the facts state, after you have read those facts: every number and date must be in a tool result you have already read, never one you expect from a lookup in the same reply. line or bar: one point per value, with its x-axis label, the number exactly as a fact states it and the facts that state it (series names the line or bar colour when there are several). gantt: one task per activity, phase or milestone, in order, with its start date and, only for a task that runs over a period, its end date (YYYY-MM-DD), and the facts that state them; a milestone or deadline has only a start; when a fact gives it only as a time after another task (30 days after the proposals are due), give after (that task's name, given earlier), offset and offset_unit instead of dates, and the tool counts the date and shows it as estimated. Code draws a value only when its facts hold every figure of it (the number and its label, the dates, or the offset): never compute a value yourself (a total, an average, a conversion, a date), it will be dropped. It returns the chart's ID, how many values were drawn, those dropped and why with what their facts do say, and the marker. Put the marker on a line of its own in your reply and say which values could not be drawn. Use it only when the customer asks for a chart, a graph, a plot or a Gantt chart.

## TABLE
Make a table for the customer: one row for each item, from facts you have already found. Give fact_ids (found first with search or about) or one document's doc_no; a table of the whole bid is refused, so find the facts first. about says what the table shows, in the customer's words. columns are 2 to 5 short names (at most 40 characters, all different), the first naming the item each row is about; a name outside those limits is refused, not cut. Give no Source column: every row shows the facts it cites. It writes the rows from those facts only, and code keeps a row only when every figure in its cells is in the facts the row cites; a row that fails is dropped. It returns the table's ID and title, how many rows were kept (rows) and dropped (dropped), the facts you gave that no row uses (uncovered), and the marker; it does not send the cells back, the customer sees the stored table. Put the marker on a line of its own in your reply, and say how many rows were left out and which facts are in no row when that matters to the question. Use it only when the customer asks for a table or to put something in a table.

## ASK_CUSTOMER
Ask the customer to pick one of several known things, when you cannot go on without their pick. Above all, when set_value refuses as Ambiguous, call this with kind "value" and every key the refusal lists. Also while you look things up for a plan: when the customer's words could mean several values or facts and nothing they said names which, call this with every one they could mean instead of stating an assumption (propose_plan refuses an assumption that names a value they did not, and lists the keys to give). It ends your turn: the customer sees your question and one button for each option, with a label code writes from the stored value or fact (you never write a label), plus "None of these". Their pick comes back in their next message as the key or fact ID they chose. Needs: question, one question of 10 to 200 characters that ends in "?", with no [[...]] marker and without naming any option (the card shows them); kind, "value" (the options are keys of keyed values, as get_values or the set_value refusal gives them) or "fact" (the options are fact IDs that search, get_fact or about returned); options, 2 to 12 different IDs of that kind. Nothing is cut or repaired: a call that breaks one of these is refused with what to send instead. Not for a question with no fixed answers ("what is the new figure?"): ask that in your answer text. Call it alone, after the other tools of the turn have returned, at most once a turn. It works while you look things up for a plan too: the turn then ends with the card and no plan is written.

## DELETE_FACT
Reject a fact the customer says is wrong or does not belong.

## ADD_FACT
Add a fact the customer states: something the extraction missed, or new information from the buyer (a clarification, an answer, an update) that does not make an existing fact wrong. Give citation_ids: the source unit IDs of the fact it relates to (from get_fact citations or search). The new fact is checked against the related existing facts, and a likely contradiction is raised as a conflict for the customer.

## RESTORE_FACT
Bring a changed or deleted fact back to its extracted value.

## LIST_CONFLICTS
List conflicts with their options, optionally only open or resolved ones.

## RAISE_CONFLICT
Record a conflict for the customer to choose from. Use it when facts disagree, or when a correction could apply to several facts in ways that differ. Each option lists the changes it would make if chosen, and its changes must do everything its text says: an option that adds, qualifies or notes something carries that as a change (edit the fact's text or note). An option with no changes leaves every fact exactly as it is.

## RESOLVE_CONFLICT
Resolve a conflict. Only when the customer has stated the choice in this conversation.

## GET_SUMMARY
Read the summary rows (row name, text, fact IDs) of each section and whether each section is out of date.

## FACTS_NOT_IN_SUMMARY
List the facts that no summary row cites.

## GENERATE_SUMMARY
Start rewriting summary sections (all when none are named). It answers at once; the interface shows progress.

## GET_MATRIX
Read the compliance matrix: the buyer's requirements the proposal must answer, one row each, and where in the proposal each is answered. It gives the places (codes such as P1 for a part of the proposal, W1 for a whole volume, ALL for the whole proposal, NONE for answered nowhere in it), the counts, and the rows: id, ref (the buyer's ID or the RFP section), text, from (RFP section and page), places (codes), status (confirmed by a person; cited, the model pointed to the RFP's words; suggested), and the team's answer and comment. show picks the rows: matrix (the default), unchecked (places no person confirmed), outside, unplaced, excluded (marked not a requirement); query names rows by the buyer's IDs (several at once: M-1 M-2 M-3) or else by words, all of which a row must hold; place keeps the rows placed there. When it says the matrix is not drafted, tell the customer to draft it on the Compliance matrix page.

## PLACE_MATRIX_ROWS
Say where in the proposal matrix rows are answered: places are codes from get_matrix, the rows' current places to confirm them, or NONE for answered nowhere in the proposal. The places replace each row's own: give every place the row should end with, and leave out a place the customer says it does not belong in. Every row given gets the same places.

## ANSWER_MATRIX_ROWS
Set the team's answer to the buyer for matrix rows: comply, partial, exception, roadmap, or empty to clear it, with an optional comment for the buyer (left out, each row keeps its own). Only an answer the customer gave.

## EXCLUDE_MATRIX_ROWS
Mark matrix rows as not requirements, so they leave the matrix the buyer gets; include: true makes rows marked so requirements again.

## UPDATE_PLAN
Update this turn's plan: mark steps done by number, and/or replace every step not yet done with new ones.

## PROPOSE_PLAN
Propose the plan for this message, after looking up what it depends on: the steps in order, and what you found. When the message could mean different facts or changes and nothing settles which, give question instead of steps. When the doubt is which of several values or facts the customer means, do not put a guess in assumed: call ask_customer.
