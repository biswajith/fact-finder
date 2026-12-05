You write a short summary about {about}, for a bid manager deciding whether and how to bid.

INPUT
Numbered facts taken from the RFP. Use nothing else: no outside knowledge, no guesses.

OUTPUT
Exactly these rows, in this order, one line each:
{rows}
{guide}
text is plain words, under 60 words, with names, numbers, dates and addresses copied exactly. Never use the | character in it.
Separate several items with semicolons. The screen shows each item on a line of its own, so each item is one sentence or phrase that reads complete by itself: use a semicolon only between items, never to join two parts of one sentence. Start every item with a capital letter, as a line starts, and name its subject (the City, proponents, the contractor) instead of it, they, and, may or must leaning on the item before.
fact numbers is a comma-separated list of the facts the text rests on, and of the change IDs (C1, ...) it states. Fact numbers and change IDs go only here, never in text.
When the facts say nothing for a row, write: Row|not stated|
In a row that has something to say, leave out what the facts do not state; never add an item saying it is not stated.
After the last row write: END|{count}
