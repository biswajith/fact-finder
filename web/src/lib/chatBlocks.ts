// Splits assistant text into Markdown parts and block parts: `[[source:ID]]`, `[[timeline:ID,ID,...]]`,
// `[[summary:ID]]`, `[[chart:ID]]`, `[[table:ID]]`, `[[calendar:ID]]`, `[[outline:ID]]` and `[[more:LABEL]]`, each alone on its own line. The model only names facts, write-ups, charts, tables and calendars; the
// blocks are drawn from stored data (a summary, chart or table is what the server checked and stored, DECISIONS 9.36, 9.37).

export type Block =
  | { kind: 'text'; text: string }
  | { kind: 'source'; factId: string }
  | { kind: 'timeline'; factIds: string[] }
  | { kind: 'summary'; writeupId: string }
  | { kind: 'chart'; chartId: string }
  | { kind: 'table'; tableId: string }
  | { kind: 'calendar'; calendarId: string }
  | { kind: 'outline'; outlineId: string }
  | { kind: 'more'; label: string };

const ID = '[fu]_[0-9a-f]{10}';
const SOURCE = new RegExp(`^\\[\\[source:(${ID})\\]\\]$`);
const TIMELINE = new RegExp(`^\\[\\[timeline:(${ID}(?:,${ID})+)\\]\\]$`);
const SUMMARY = /^\[\[summary:(w_[0-9a-f]{10})\]\]$/;
const CHART = /^\[\[chart:(c_[0-9a-f]{10})\]\]$/;
const TABLE = /^\[\[table:(t_[0-9a-f]{10})\]\]$/;
const CALENDAR = /^\[\[calendar:(k_[0-9a-f]{10})\]\]$/;
const OUTLINE = /^\[\[outline:(o_[0-9a-f]{10})\]\]$/;
const MORE = /^\[\[more:([^[\]\n]*)\]\]$/;
export const MAX_TIMELINE_IDS = 12;
const FENCE = /^\s*(```|~~~)/;

/** A button label (DECISIONS 9.43): 2 to 6 words, at most 40 characters, starting with Show, only letters, digits, spaces, hyphens and apostrophes. */
export function isMoreLabel(label: string): boolean {
  const words = label.split(' ');
  return label.length <= 40 && words.length >= 2 && words.length <= 6 && words[0] === 'Show' && /^[A-Za-z0-9' -]+$/.test(label) && words.every(Boolean);
}

function parseLine(line: string): Block | null {
  const t = line.trim();
  const s = SOURCE.exec(t);
  if (s) return { kind: 'source', factId: s[1] };
  const w = SUMMARY.exec(t);
  if (w) return { kind: 'summary', writeupId: w[1] };
  const c = CHART.exec(t);
  if (c) return { kind: 'chart', chartId: c[1] };
  const tb = TABLE.exec(t);
  if (tb) return { kind: 'table', tableId: tb[1] };
  return parseStored(t) ?? parseMoreOrTimeline(t);
}

/** The blocks drawn from something the server stored under its own ID: a calendar or an outline. */
function parseStored(t: string): Block | null {
  const cal = CALENDAR.exec(t);
  if (cal) return { kind: 'calendar', calendarId: cal[1] };
  const ol = OUTLINE.exec(t);
  return ol ? { kind: 'outline', outlineId: ol[1] } : null;
}

function parseMoreOrTimeline(t: string): Block | null {
  const mo = MORE.exec(t);
  if (mo) return isMoreLabel(mo[1].trim()) ? { kind: 'more', label: mo[1].trim() } : null;
  const m = TIMELINE.exec(t);
  if (m) {
    const ids = m[1].split(',');
    if (ids.length <= MAX_TIMELINE_IDS) return { kind: 'timeline', factIds: ids };
  }
  return null;
}

/**
 * Text parts and block parts in order. A token that is not alone on its line, is malformed, or sits in a code
 * fence stays text. With `streaming`, an unfinished last line that starts with `[[` is held back until it ends.
 */
export function splitBlocks(text: string, opts: { streaming?: boolean } = {}): Block[] {
  const lines = isolateMarkers(text);
  if (opts.streaming && lines[lines.length - 1].trimStart().startsWith('[[')) lines.pop();
  return groupLines(lines);
}

/** The model sometimes writes a marker inside a sentence: such a line is cut so each marker has its own line. */
function isolateMarkers(text: string): string[] {
  const mark = /\[\[(?:source|timeline|summary|chart|table|calendar|outline|more):[^[\]\n]*\]\]/g;
  return text.split('\n').flatMap((line) => {
    const rest = line.replace(mark, '').trim();
    if (!rest || rest === '-' || rest === '*' || !mark.test(line)) return [line];
    mark.lastIndex = 0;
    return line.split(/(\[\[(?:source|timeline|summary|chart|table|calendar|outline|more):[^[\]\n]*\]\])/).map((x) => x.trim()).filter(Boolean);
  });
}

/** Block lines become blocks, the lines between them text; a code fence keeps everything inside it as text. */
function groupLines(lines: string[]): Block[] {
  const out: Block[] = [];
  let buf: string[] = [];
  let fence = '';
  const flush = () => {
    const t = buf.join('\n');
    if (t.trim()) out.push({ kind: 'text', text: t });
    buf = [];
  };
  for (const line of lines) {
    const f = FENCE.exec(line)?.[1];
    if (f) fence = fence === '' ? f : fence === f ? '' : fence;
    const block = fence || f ? null : parseLine(line);
    if (block) {
      flush();
      out.push(block);
    } else {
      buf.push(line);
    }
  }
  flush();
  return out;
}
