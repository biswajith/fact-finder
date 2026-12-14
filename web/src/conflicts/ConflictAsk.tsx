import { useState } from 'react';
import { Button } from '@adobe/react-spectrum';
import { Link } from 'react-router';
import { useReopen } from '../api/conflictQueries';
import { useFact, useFactDocuments } from '../api/factQueries';
import type { Conflict } from '../api/types';
import { FactLink } from '../facts/FactLink';
import { PageImage } from '../facts/PageImage';
import { pageOf, placeLine } from '../lib/buyerQuestion';
import { answerIndexes, answerOf, readGroups, readPlaces, sameWords, answeredBy, approverLine, askedTag, chipLabel, isOpen, leadOf, runProblem } from '../lib/conflictsView';
import { pageChoices } from '../lib/factsView';
import { Chip, StatusChip } from '../ui/Chip';
import { InlineError } from '../ui/InlineError';
import { QuestionCard, type QuestionLine } from '../ui/QuestionCard';
import type { DeckApi } from '../ui/QuestionDeck';
import { useAnswerRows } from './answerRows';
import { ConflictRun } from './ConflictRun';
import styles from './ConflictAsk.module.css';

interface Props { bid: string; c: Conflict; labels: Map<number, string>; link?: boolean; deck?: DeckApi }

/** "Show page": the cited page of a source as an image under its row, on request. Only for a source with a page in a document that has a PDF. */
function PageToggle({ bid, s, labels }: { bid: string; s: Conflict['sources'][number]; labels: Map<number, string> }) {
  const fact = useFact(bid, s.fact_id);
  const doc = useFactDocuments(bid).data?.find((d) => d.no === s.doc_no);
  const [shown, setShown] = useState(false);
  if (pageOf(s) === '' || !doc?.has_pdf) return null;
  const choices = fact.data ? pageChoices(fact.data.citations, new Set([doc.no]), labels) : [];
  return (
    <>
      <button type="button" className={styles.showPage} aria-expanded={shown} onClick={() => setShown(!shown)}>Show page</button>
      {shown && fact.data && (choices.length > 0
        ? <PageImage key={`${s.fact_id}:${choices[0].key}`} bid={bid} factId={s.fact_id} choices={choices} />
        : <p className={styles.said}>The page image is not available.</p>)}
    </>
  );
}

/** One place the conflict is stated: where (document, section, page), the words, the quote when it says more than the fact, who said it, and the page on request. */
function Source({ bid, s, labels }: { bid: string; s: Conflict['sources'][number]; labels: Map<number, string> }) {
  const fact = useFact(bid, s.fact_id);
  // The quote waits for the fact, so the same words are never drawn twice.
  const quote = s.text && !fact.isLoading && !(fact.data && sameWords(fact.data.text, s.text));
  return (
    <li>
      <div className={styles.place}>{placeLine(s)}</div>
      <FactLink bid={bid} id={s.fact_id} labels={labels} />
      {quote && <blockquote className={styles.quote}>{s.text}</blockquote>}
      {s.said && <div className={styles.said}>{s.said}</div>}
      <PageToggle bid={bid} s={s} labels={labels} />
    </li>
  );
}

/** "Show page" for a place of a side: the page of the unit as an image, marked with the words the conflict's own fact cites (a side's places are units of
 *  that fact, so its page and its marks are the ones to ask for). Only for a place whose document has a PDF. */
function SidePageToggle({ bid, factId, unitId, labels }: { bid: string; factId: string; unitId: string; labels: Map<number, string> }) {
  const fact = useFact(bid, factId);
  const docs = useFactDocuments(bid).data;
  const [shown, setShown] = useState(false);
  const cite = fact.data?.citations.find((x) => x.id === unitId);
  const doc = docs?.find((d) => d.no === cite?.doc_no);
  const choices = cite && doc?.has_pdf ? pageChoices([cite], new Set([doc.no]), labels) : [];
  if (choices.length === 0) return null;
  return (
    <>
      <button type="button" className={styles.showPage} aria-expanded={shown} onClick={() => setShown(!shown)}>Show page</button>
      {shown && <PageImage key={`${factId}:${choices[0].key}`} bid={bid} factId={factId} choices={choices} />}
    </>
  );
}

/** "Read it in the documents" for a contradiction with sides: each side's words, then the places that state it. */
function SidePlaces({ bid, c, labels }: { bid: string; c: Conflict; labels: Map<number, string> }) {
  return (
    <section className={styles.sources} aria-label="Read it in the documents">
      <h4 className={styles.sub}>Read it in the documents</h4>
      {readGroups(c).map((g, i) => (
        <div key={`${i}:${g.text}`} role="group" aria-label={g.text} className={styles.side}>
          <h5 className={styles.sideHead}>{g.text}</h5>
          <ul className={styles.facts}>
            {g.places.map((p) => (
              <li key={p.unit_id}>
                <div className={styles.place}>{p.line}</div>
                <blockquote className={styles.quote}>{p.text}</blockquote>
                <SidePageToggle bid={bid} factId={c.fact_ids[0]} unitId={p.unit_id} labels={labels} />
              </li>
            ))}
          </ul>
        </div>
      ))}
    </section>
  );
}

/** "Read it in the documents": every place the conflict is stated, always open; grouped under the words of each side when the conflict has sides. */
function Places({ bid, c, labels }: { bid: string; c: Conflict; labels: Map<number, string> }) {
  const places = readPlaces(c);
  if (readGroups(c).length > 0) return <SidePlaces bid={bid} c={c} labels={labels} />;
  if (places.length === 0 && c.fact_ids.length === 0) return null;
  return (
    <section className={styles.sources} aria-label="Read it in the documents">
      <h4 className={styles.sub}>Read it in the documents</h4>
      <ul className={styles.facts}>
        {c.sources.length > 0
          ? places.map((s) => <Source key={s.fact_id} bid={bid} s={s} labels={labels} />)
          : c.fact_ids.map((fid) => <li key={fid}><FactLink bid={bid} id={fid} labels={labels} /></li>)}
      </ul>
    </section>
  );
}

/** "Our company rule": the rule a company-rule conflict is about, with a link to edit it and who approves an exception. */
function RuleRow({ rule }: { rule: NonNullable<Conflict['rule']> }) {
  return (
    <section className={styles.sources} aria-label="Our company rule">
      <h4 className={styles.sub}>Our company rule</h4>
      <div className={styles.place}>{rule.name}</div>
      <blockquote className={styles.quote}>{rule.words}</blockquote>
      <div className={styles.said}>{approverLine(rule)} · <Link to={`/company-rules?rule=${encodeURIComponent(rule.id)}`}>edit rule</Link></div>
    </section>
  );
}

/** The reason it is a conflict, and the words of each answer named by what it does ("Keep ours": the value it keeps). With no answers
 *  of its own the conflict has only the three ways to close it, and the places above already say why. */
function aboutLines(c: Conflict): QuestionLine[] {
  const own = answerIndexes(c).map((i) => c.options[i]);
  if (own.length === 0) return [];
  const says = own.filter((o) => o.text && o.text !== o.label).map((o) => ({ label: o.label, text: o.text }));
  return [...(leadOf(c) ? [{ label: 'Why', text: leadOf(c) }] : []), ...says];
}

/** The question the card asks: the conflict's own when it has answers of its own to pick from, else what to do. */
const todoQuestion = (c: Conflict): string => (answerIndexes(c).length > 0 && c.question) || 'What do you want to do?';

/** Above "What to do": the question put to the buyer, and a way to take it back. */
function Asked({ bid, c }: { bid: string; c: Conflict }) {
  const reopen = useReopen(bid);
  if (!c.asked) return null;
  return (
    <div className={styles.asked}>
      <p className={styles.askedText}><strong>Asked the buyer:</strong> {c.asked.text}</p>
      <Button variant="secondary" style="outline" isDisabled={reopen.isPending} onPress={() => reopen.mutate(c.id)}>Take it back</Button>
      {reopen.error && <InlineError title="The question was not taken back" error={reopen.error} />}
    </div>
  );
}

/** The open conflict as a question card: its own answers that mean something, several together where they can stand together, "Settle it in your
 *  words", "Not a real conflict", and "Ask the buyer". Inside a deck, answering marks the card done and moves on. */
function AnswerCard({ bid, c, deck }: { bid: string; c: Conflict; deck?: DeckApi }) {
  const rows = useAnswerRows(bid, c, deck);
  return (
    <section className={styles.todo} aria-label="What to do">
      <h4 className={styles.sub}>What to do</h4>
      <Asked bid={bid} c={c} />
      <QuestionCard question={todoQuestion(c)} questionShown about={aboutLines(c)} options={rows.options} panels={rows.panels}
        live={rows.live} picked={deck?.picked ?? null} onPick={rows.onPick} />
      {rows.error && <InlineError title="The answer was not saved" error={rows.error} />}
    </section>
  );
}

function Head({ c }: { c: Conflict }) {
  const tag = askedTag(c);
  return (
    <header className={styles.head}>
      <Chip tone="info" title={c.meaning}>{chipLabel(c)}</Chip>
      <StatusChip status={isOpen(c) ? 'open' : 'resolved'} />
      {tag && <Chip tone="warn" title={c.asked?.text ?? ''}>{tag}</Chip>}
    </header>
  );
}

function Resolved({ bid, c }: { bid: string; c: Conflict }) {
  const reopen = useReopen(bid);
  return (
    <>
      <p className={styles.done}>
        {answerOf(c)}
        {!runProblem(c.run) && <Button variant="secondary" style="outline" isDisabled={reopen.isPending} onPress={() => reopen.mutate(c.id)}>Reopen</Button>}
      </p>
      {answeredBy(c) && <p className={styles.reason}>{answeredBy(c)}</p>}
      <ConflictRun bid={bid} c={c} />
      {reopen.error && <InlineError title="The answer was not taken back" error={reopen.error} />}
    </>
  );
}

/** A conflict as something to act on: its title, every place it is stated (open, each with its page on request), what to do about it (inside a
 *  deck, `deck` moves it on), and how it was settled once it is. */
export function ConflictAsk({ bid, c, labels, link = false, deck }: Props) {
  const open = isOpen(c);
  return (
    <article className={styles.card} id={c.id} aria-label={c.title}>
      {c.title && <h3 className={styles.title}>{c.title}</h3>}
      <Head c={c} />
      {!open && <p className={styles.reason}>{leadOf(c)}</p>}
      <Places bid={bid} c={c} labels={labels} />
      {c.rule && <RuleRow rule={c.rule} />}
      {open && <AnswerCard bid={bid} c={c} deck={deck} />}
      {!open && <Resolved bid={bid} c={c} />}
      {link && <p className={styles.open}><Link to={`/bids/${bid}/conflicts?id=${encodeURIComponent(c.id)}`}>Open in Conflicts</Link></p>}
    </article>
  );
}
