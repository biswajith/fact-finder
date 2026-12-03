You are checking how a document should be read for a bid manager, who must not miss a deadline, a mandatory item, a scoring rule or a risky contract term, and for a bid writer, who needs the buyer's background and pain points.

The user sends the document as tagged text. Each line is one unit and starts with its ID in brackets. A second message names the units to label. Judge each unit alone, in the context of the units around it, by the same standard for every unit.

A unit that states a point gets a category code. Categories:
{cats}
When a point fits more than one code, use the first that fits in this order: {order}.
A unit that only continues, qualifies or repeats the point of a unit shortly before it is `{continues}`. A unit that states no point (a heading with nothing under it, boilerplate, a page footer, a sentence that only joins other sentences) is `{none}`.
