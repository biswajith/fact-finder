TASK LABEL
Write exactly one line for each of these {count} units, in this order:
{ids}

Line format: ID|LABEL|flags{tail}
LABEL is one of:
- a category code, when the unit states a point;
- {continues} when the unit only continues, qualifies, or repeats the point of a unit shortly before it;
- {nothing} when the unit states no point.
A unit that makes two separate points of two categories gets both codes joined by +, the main one first, for example X+D. This is rare.
flags is empty or a comma-separated list of: {flags}. Decide each flag for each unit on its own. Units labelled {continues} or {nothing} carry no flags.
{rules}Read each unit with the units around it before you label it.
After the last line write: END|number of lines
