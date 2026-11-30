import { Button } from '@adobe/react-spectrum';
import { intakeBid, intakePlan } from '../durham';
import { Chip } from '../ui/Chip';
import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';
import { useRoute } from '../router';
import styles from './BidHomePage.module.css';

interface Step { title: string; line: string; state: 'done' | 'current' | 'todo' }

/** What a bid shows before its first read: the intake steps, from the bid and the plan the server gave. */
export function BidHomePage() {
  const { go } = useRoute();
  const docs = intakeBid.documents;
  const gaps = docs.filter((d) => d.missing.length).length;
  const steps: Step[] = [
    { title: 'Bid details', line: [intakeBid.customer, intakeBid.due && `due ${intakeBid.due}`].filter(Boolean).join(', '), state: 'done' },
    { title: 'Documents', line: `${docs.length} added, ${docs.filter((d) => d.confirmed).length} confirmed${gaps ? `, ${gaps} need details` : ''}. Without a model the types are guesses: check each.`, state: 'current' },
    { title: 'Call speakers', line: 'Known once the document types are confirmed', state: 'todo' },
    { title: 'Review and start', line: `Estimated ${intakePlan.total_calls} model calls`, state: 'todo' },
    { title: 'Reading', line: 'Not started', state: 'todo' },
  ];
  return (
    <div className={page.page}>
      <PageHead title={intakeBid.name} sub={[intakeBid.customer, intakeBid.due && `Due ${intakeBid.due}`].filter(Boolean).join(' · ')}>
        <Button variant="accent" onPress={() => go(`/bids/${intakeBid.bid_id}/intake`)}>Continue with documents</Button>
      </PageHead>
      <div className={page.card}>
        <h2 className={styles.h}>Get this bid ready to read</h2>
        <p className={`${page.muted} ${styles.lede}`}>The facts, conflicts and values appear here once the documents have been read.</p>
        <ol className={styles.steps}>
          {steps.map((s, i) => (
            <li key={s.title} className={`${styles.step} ${styles[s.state]}`}>
              <span className={styles.dot} aria-hidden>{s.state === 'done' ? '✓' : i + 1}</span>
              <div>
                <div className={styles.title}>{s.title} {s.state === 'current' && <Chip tone="accent">Next</Chip>}</div>
                <div className={`${page.muted} ${page.small}`}>{s.line}</div>
              </div>
            </li>
          ))}
        </ol>
      </div>
    </div>
  );
}
