TASK LABEL
Answer for each of these {count} units, in this order:
{ids}

Answer format: JSON that follows the schema you were given. {who} these fields: {fields}.
label is one of:
- a category code, when the unit states a point;
- {continues} when the unit only continues, qualifies, or repeats the point of a unit shortly before it;
- {nothing} when the unit states no point.
A unit that makes two separate points of two categories gets the main one in label and the other in also. This is rare; also is empty otherwise.
flags is a list of any of: {flags}. Decide each flag for each unit on its own. Units labelled {continues} or {nothing} carry no flags.{more}{rules}Read each unit with the units around it before you label it.
