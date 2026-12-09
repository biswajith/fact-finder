// Splits an answer of the Bids-page chat into text, source, open and output parts. The server keeps only the markers that name a bid the
// workspace has (and, for a fact, a fact that bid has); the page still drops every marker it does not draw.
//   `[[source:BID/FACT]]`  a fact of a bid, alone on its line      `[[open:BID]]`  a button that opens the bid
//   `[BID/f_...]`          an inline cite, drawn as a chip inside the sentence (see `linkifyCites`)
//   `[[chart:BID/ID]]`     also `calendar`, `table`, `summary`: an output a bid has stored, drawn as the bid chat draws it
// Any other marker (the bid chat's timeline, outline...) belongs to one bid's chat and is dropped.

export type HomeBlock =
  | { kind: 'text'; text: string }
  | { kind: 'source'; bid: string; factId: string }
  | { kind: 'open'; bid: string }
  | { kind: 'output'; output: OutputKind; bid: string; id: string };

export type OutputKind = 'chart' | 'calendar' | 'table' | 'summary';

const MARKER = /\[\[([a-z]+):([^[\]\n]*)\]\]/g;
const SOURCE = /^([A-Za-z0-9_-]+)\/([fu]_[A-Za-z0-9]+)$/;
// The ids are the ones the bid chat stores (`lib/chatBlocks.ts`).
const OUTPUT_ID: Record<OutputKind, string> = { chart: 'c', calendar: 'k', table: 't', summary: 'w' };
const OPEN = /^[A-Za-z0-9_-]+$/;
const FENCE = /^\s*(```|~~~)/;

function blockOf(kind: string, value: string): HomeBlock | null {
  const v = value.trim();
  if (kind === 'source') {
    const m = SOURCE.exec(v);
    return m ? { kind: 'source', bid: m[1], factId: m[2] } : null;
  }
  if (kind === 'open') return OPEN.test(v) ? { kind: 'open', bid: v } : null;
  if (kind in OUTPUT_ID) {
    const output = kind as OutputKind;
    const m = new RegExp(`^([A-Za-z0-9_-]+)/(${OUTPUT_ID[output]}_[0-9a-f]{10})$`).exec(v);
    return m ? { kind: 'output', output, bid: m[1], id: m[2] } : null;
  }
  return null;
}

/** With `streaming`, a marker that has begun (`[[`) and not ended, or an inline cite that has begun (`[bid/f_`), is held back until it ends. */
function held(text: string): string {
  const at = text.lastIndexOf('[[');
  const open = at >= 0 && text.indexOf(']]', at) < 0 ? text.slice(0, at) : text;
  return open.replace(/\[[A-Za-z0-9_/-]*$/, '');
}

/** The text before each marker of a line goes to `text`; a marker that is known goes to `block`, an unknown one is dropped. Returns the text after the last marker. */
function eachMarker(line: string, text: (t: string) => void, block: (b: HomeBlock) => void): string {
  let last = 0;
  for (const m of line.matchAll(MARKER)) {
    text(line.slice(last, m.index));
    last = (m.index ?? 0) + m[0].length;
    const b = blockOf(m[1], m[2]);
    if (b) block(b);
  }
  return line.slice(last);
}

/** Text parts and block parts in order. A marker in a code fence stays text; an unknown or malformed marker is dropped. */
export function splitHomeBlocks(text: string, opts: { streaming?: boolean } = {}): HomeBlock[] {
  const out: HomeBlock[] = [];
  let buf = '';
  let fence = '';
  const flush = () => {
    if (buf.trim()) out.push({ kind: 'text', text: buf.replace(/^\n+|\s+$/g, '') });
    buf = '';
  };
  const lines = (opts.streaming ? held(text) : text).split('\n');
  lines.forEach((line, i) => {
    const f = FENCE.exec(line)?.[1];
    if (f) fence = fence === '' ? f : fence === f ? '' : fence;
    const end = i < lines.length - 1 ? '\n' : '';
    if (fence || f) { buf += line + end; return; }
    const rest = eachMarker(line, (t) => { buf += t; }, (b) => { flush(); out.push(b); });
    buf += rest + end;
  });
  flush();
  return out;
}

const CITE = /(?<!\[)\[([A-Za-z0-9_-]+)\/([fu]_[A-Za-z0-9]+)\](?!\])/g;
const FENCE_OR_CODE = /(```[\s\S]*?(?:```|$)|~~~[\s\S]*?(?:~~~|$)|`[^`\n]*`)/;

/** The inline cites `[BID/f_...]` of a text part as Markdown links `[](cite:BID/f_...)`, which the page draws as chips; code is left alone. */
export function linkifyCites(md: string): string {
  return md.split(FENCE_OR_CODE).map((part, i) => (i % 2 === 1 ? part : part.replace(CITE, '[](cite:$1/$2)'))).join('');
}

/** The bid and fact of a `cite:BID/FACT` link, or null for any other address. */
export function citeOf(href: string | undefined): { bid: string; factId: string } | null {
  const m = href?.startsWith('cite:') ? SOURCE.exec(href.slice(5)) : null;
  return m ? { bid: m[1], factId: m[2] } : null;
}
