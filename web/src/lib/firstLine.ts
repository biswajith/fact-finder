// The one short line a closed Overview card shows: the first sentence of its answer as plain text. Nothing here knows about React.

const MAX = 140;
const FENCE = /```[\s\S]*?(?:```|$)|~~~[\s\S]*?(?:~~~|$)/g;
const MARKER = /\[\[[^\]\n]*\]\]/g;
const CITE = /\[[A-Za-z0-9_-]+\/[fu]_[A-Za-z0-9]+\]/g;

/** One markdown line as plain words: no heading marks, list bullets, emphasis, links (their text stays), images or code ticks. */
function plain(line: string): string {
  return line
    .replace(/!\[[^\]]*\]\([^)]*\)/g, '')
    .replace(/\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/^\s*(#{1,6}\s+|>\s*|[-*+]\s+|\d+[.)]\s+)+/, '')
    .replace(/[*_`~]+/g, '')
    .replace(/\s+/g, ' ')
    .trim();
}

/** A table row or its rule is not a sentence. */
const isTable = (line: string): boolean => /^\s*\|/.test(line) || /^\s*[-:| ]{3,}$/.test(line);

/** The first sentence of the first line with words in it, at most 140 characters (cut at a word, with an ellipsis); '' when there is none. */
export function firstLine(answer: string): string {
  const text = answer.replace(FENCE, '\n').replace(MARKER, '').replace(CITE, '');
  for (const raw of text.split('\n')) {
    if (isTable(raw)) continue;
    const line = plain(raw);
    if (!/[\p{L}\p{N}]/u.test(line)) continue;
    const sentence = /^.*?[.!?](?=\s|$)/.exec(line)?.[0] ?? line;
    if (sentence.length <= MAX) return sentence;
    return `${sentence.slice(0, MAX).replace(/\s+\S*$/, '').replace(/[,;:.\s]+$/, '')}…`;
  }
  return '';
}
