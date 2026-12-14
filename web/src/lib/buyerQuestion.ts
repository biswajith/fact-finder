// Where a conflict's facts are stated, and the question to put to the buyer about it. Written by code, never by a model.
import type { Conflict } from '../api/types';

type Source = Conflict['sources'][number];

const present = (parts: (string | false | null | undefined)[]): string[] => parts.filter((p): p is string => Boolean(p));

/** The page a source names; '' for one with no page (a call or notes has page 0). */
export const pageOf = (s: Pick<Source, 'page'>): string => (s.page === '0' ? '' : s.page);

/** Where a source is stated, for the row on the card: "RFP · 3.17 Proposal Format · page 14" (parts that are not known are left out). */
export const placeLine = (s: Pick<Source, 'doc_label' | 'section' | 'page'>): string =>
  present([s.doc_label, s.section, pageOf(s) && `page ${pageOf(s)}`]).join(' · ');

/** The title as a sentence: trimmed, and ended with a full stop unless it already ends with one, a question mark an exclamation mark or an ellipsis. */
const sentence = (t: string): string => {
  const one = t.replace(/\s+/g, ' ').trim();
  return one && !/[.?!…]$/.test(one) ? `${one}.` : one;
};

/** "See 3.10 UBE Participation, page 11; 3.17 Proposal Format, page 14." The document label is added to a place only when the sources span more
 *  than one document. A place stated twice is named once; '' when no source has a place. */
function seeLine(sources: Pick<Source, 'doc_no' | 'doc_label' | 'section' | 'page'>[]): string {
  const several = new Set(sources.map((s) => s.doc_no)).size > 1;
  const places = sources.map((s) => present([several && s.doc_label, s.section, pageOf(s) && `page ${pageOf(s)}`]).join(', ')).filter(Boolean);
  const once = [...new Set(places)];
  return once.length ? `See ${once.join('; ')}.` : '';
}

/** The question to send the buyer about a conflict, as a first draft the person edits: the title as a sentence, the places, and a request to confirm. */
export const buyerQuestion = (c: Pick<Conflict, 'title' | 'sources'>): string =>
  present([sentence(c.title), seeLine(c.sources), 'Please confirm which is correct.']).join(' ');
