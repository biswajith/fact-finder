import { useEffect, useState } from 'react';
import { browserStore, readSince, writeVisit } from '../lib/lastVisit';
import { Briefing } from './Briefing';
import { HomeBox } from './HomeBox';
import { NeedsYou } from './NeedsYou';
import styles from './Home.module.css';

const greeting = (now: Date) => (now.getHours() < 12 ? 'Good morning.' : now.getHours() < 18 ? 'Good afternoon.' : 'Good evening.');

/** The landing page: ask the assistant, what changed since the last visit, and the bids that need you. */
export function HomePage() {
  const [now] = useState(() => new Date());
  // "Since your last visit" is fixed when the page opens; the visit is written when it is left.
  const [since] = useState(() => readSince(browserStore()));
  useEffect(() => () => writeVisit(browserStore()), []);
  return (
    <div className={styles.wrap}>
      <div className={styles.hero}>
        <div className={styles.date}>{now.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })}</div>
        <h1 className={styles.title}>{greeting(now)} <span>What do you need to know?</span></h1>
        <div className={styles.composer}><HomeBox /></div>
      </div>
      <Briefing since={since} />
      <NeedsYou />
    </div>
  );
}
