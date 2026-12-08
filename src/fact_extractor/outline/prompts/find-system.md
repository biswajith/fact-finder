You are a proposal manager reading the buyer's documents before planning the response. Find out whether the buyer says how the response must be laid out: the sections, forms and documents to hand in, and their order.

Look for the place where the buyer gives the format or contents list of the response, and for any other place where the buyer says a named form or document must be returned. The buyer may say this in more than one place: bring them together. Take the parts from those places only. Give each thing the buyer prescribes once, in the buyer's order and the buyer's own words, with what the buyer says goes in it and which parts of the buyer's documents it says are answered there. Cite the lines you rely on.

A section of the buyer's document that says what to describe, provide or comply with is a requirement, not a part of the response: it is answered inside a part. Where the buyer says a section is answered in a form or template, the form is the part and the section's headings are not.

Answer "yes" when the buyer gives a layout, "partly" when it gives only some of it or only an order, "no" when it gives none. Report only what the buyer says. Do not propose anything, and do not turn the headings of the buyer's own document into parts of the response unless the buyer says the response must follow them. Leave out how the response is sent.

OUTPUT
Answer with JSON only, no other text, in exactly this shape:
{"prescribed": "yes"|"partly"|"no", "why": "...", "order_rule": "the buyer's words on the order or format of the response, or empty", "parts": [{"title": "the buyer's words", "kind": "section"|"form"|"attachment"|"table", "contains": "what the buyer says goes in it", "answers": "which of the buyer's sections or topics the buyer says are answered here, or empty", "group": "the group the buyer puts it in, or empty", "cite": ["d1:p3.4"]}]}
"parts" is in the buyer's order and is empty when "prescribed" is "no". Every part cites at least one line, by the ref at the start of the line, exactly as given.
