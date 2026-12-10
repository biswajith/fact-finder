import { Cell, Column, Row, TableBody, TableHeader, TableView } from '@adobe/react-spectrum';
import { useReport } from '../api/devQueries';
import type { Report } from '../api/blobs';
import type { CardCost } from '../api/types';
import { docLabels, labelOf } from '../lib/factsView';
import { reasonText } from '../lib/cardsView';
import { dollars, num, readingCost, secondsWords, tokenTotals } from '../lib/devView';
import { useCurrentBid } from '../shell/useCurrentBid';
import { InlineError } from '../ui/InlineError';
import styles from './DeveloperPage.module.css';

function Stat({ v, l }: { v: string | number; l: string }) {
  return <div className={styles.stat}><div className={styles.v}>{v}</div><div className={styles.l}>{l}</div></div>;
}

const height = (rows: number, most: number) => Math.min(most, 56 + rows * 48);

/** The report of the build, one row for each document. It is empty until the bid has been read. */
function useReportData() {
  const bid = useCurrentBid();
  const q = useReport(bid.bid_id);
  return { q, labels: docLabels(bid.documents) };
}

function Failed({ error }: { error: unknown }) {
  return <InlineError title="The report could not be loaded" error={error} />;
}

export function RunReport() {
  const { q, labels } = useReportData();
  if (q.isError) return <Failed error={q.error} />;
  const r: Report | undefined = q.data;
  if (!r) return null;
  return (
    <>
      {r.problems.length > 0 && <InlineError title="Damaged files" error={r.problems.join(' ')} />}
      <div className={styles.stats}>
        <Stat v={num(r.build?.facts ?? 0)} l="facts in the bid" />
        <Stat v={r.build?.documents.length ?? 0} l="documents read" />
        <Stat v={r.build?.pages ?? 0} l="pages" />
      </div>
      <TableView aria-label="Run report" height={height(r.documents.length, 420)} marginTop="size-200">
        <TableHeader>
          <Column key="doc" width="3fr">Document</Column>
          <Column key="facts" align="end">Facts</Column>
          <Column key="votes" align="end">Per point</Column>
          <Column key="agreed" align="end">Agreed</Column>
          <Column key="split" align="end">Split</Column>
          <Column key="calls" align="end">Model calls</Column>
          <Column key="secs" align="end">Time</Column>
        </TableHeader>
        <TableBody items={r.documents}>
          {(d) => (
            <Row key={d.no}>
              <Cell>{labelOf(labels, d.no)}</Cell><Cell>{d.report.facts}</Cell><Cell>{d.report.votes}</Cell><Cell>{d.report.facts_votes_agreed}</Cell>
              <Cell>{d.report.facts_votes_split}</Cell><Cell>{d.calls}</Cell><Cell>{secondsWords(d.report.seconds.total)}</Cell>
            </Row>
          )}
        </TableBody>
      </TableView>
      <p className={styles.note}>Each point is read several times. Agreed and split count the points on which the readings did, and did not, give the same answer.</p>
    </>
  );
}

/** What writing the Overview's cards cost: one row for each card, with when it was last written, why, and what failed. */
function CardCosts({ cards, total }: { cards: CardCost[]; total: number }) {
  return (
    <>
      <TableView aria-label="Cards" height={height(cards.length, 420)} marginTop="size-300">
        <TableHeader>
          <Column key="card" width="2fr">Card</Column>
          <Column key="at" width="2fr">Written at</Column>
          <Column key="why" width="2fr">Reason</Column>
          <Column key="usd" align="end">Cost</Column>
          <Column key="err" width="3fr">Error</Column>
        </TableHeader>
        <TableBody items={cards}>
          {(c) => (
            <Row key={c.card}>
              <Cell>{c.card}</Cell><Cell>{c.written_at ? c.written_at.slice(0, 16).replace('T', ' ') : ''}</Cell><Cell>{c.reason ? reasonText(c.reason) : ''}</Cell>
              <Cell>{dollars(c.cost_usd)}</Cell><Cell>{c.error}</Cell>
            </Row>
          )}
        </TableBody>
      </TableView>
      <p className={styles.note}>Cards: {dollars(total)} in all.</p>
    </>
  );
}

export function Costs() {
  const { q, labels } = useReportData();
  if (q.isError) return <Failed error={q.error} />;
  const r = q.data;
  if (!r) return null;
  const t = tokenTotals(r.documents);
  return (
    <>
      <div className={styles.stats}>
        <Stat v={dollars(readingCost(r.documents))} l="reading the documents" />
        <Stat v={dollars(r.cards_cost_usd)} l="writing the cards" />
        <Stat v={num(t.input)} l="input tokens" />
        <Stat v={num(t.output)} l="output tokens" />
      </div>
      <TableView aria-label="Cost per document" height={height(r.documents.length, 320)} marginTop="size-200">
        <TableHeader>
          <Column key="doc" width="3fr">Document</Column>
          <Column key="in" align="end">Input tokens</Column>
          <Column key="out" align="end">Output tokens</Column>
          <Column key="calls" align="end">Calls</Column>
          <Column key="usd" align="end">Cost</Column>
        </TableHeader>
        <TableBody items={r.documents}>
          {(d) => <Row key={d.no}><Cell>{labelOf(labels, d.no)}</Cell><Cell>{num(d.input_tokens)}</Cell><Cell>{num(d.output_tokens)}</Cell><Cell>{d.calls}</Cell><Cell>{dollars(d.cost_usd)}</Cell></Row>}
        </TableBody>
      </TableView>
      <p className={styles.note}>Estimated dollars at the list price of {r.model}, cached input at its cached rate. Each document's calls include its RELATE calls.</p>
      <CardCosts cards={r.cards} total={r.cards_cost_usd} />
    </>
  );
}
