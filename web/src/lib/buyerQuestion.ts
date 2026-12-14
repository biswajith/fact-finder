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

type Side = Conflict['sides'][number];
type Place = Side['places'][number];

const listed = (items: string[]): string => (items.length < 2 ? items.join('') : `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`);

/** A place as a sentence names it: "2.1 Schedule (page 3)"; the document first ("RFP, 2.1 Schedule (page 3)") when the sides span more than one. */
const placeName = (p: Pick<Place, 'doc_label' | 'section' | 'page'>, withDoc: boolean): string =>
  present([present([withDoc && p.doc_label, p.section]).join(', '), pageOf(p) && `(page ${pageOf(p)})`]).join(' ');

/** "2.1 Schedule (page 3) and 5.4 Term (page 9) say proposals are due 1 June": the places of one side, each named once, and its words. */
function sideSentence(side: Side, withDoc: boolean): string {
  const names = [...new Set(side.places.map((p) => placeName(p, withDoc)).filter(Boolean))];
  const words = side.text.replace(/\s+/g, ' ').trim().replace(/[.?!…]+$/, '');
  return `${names.length ? listed(names) : 'A part of the document'} ${names.length > 1 ? 'say' : 'says'} ${words}`;
}

/** The question to send the buyer about a conflict, as a first draft the person edits. A contradiction with sides says what each side states and
 *  where; any other: the title as a sentence and the places. Then a request to confirm. */
export function buyerQuestion(c: Pick<Conflict, 'title' | 'sources'> & { sides?: Conflict['sides'] }): string {
  const sides = (c.sides ?? []).filter((s) => s.text.trim() !== '');
  if (sides.length >= 2) {
    const withDoc = new Set(sides.flatMap((s) => s.places.map((p) => p.doc_label))).size > 1;
    return `${sides.map((s) => sideSentence(s, withDoc)).join('; ')}. Please confirm which is correct.`;
  }
  return present([sentence(c.title), seeLine(c.sources), 'Please confirm which is correct.']).join(' ');
}
