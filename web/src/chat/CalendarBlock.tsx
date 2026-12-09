// A calendar the chat made, from what the server stored, never from the model's own text: the events in date order, each with the
// fact it comes from, a link that downloads them as an .ics file, and the dates that were left out and why.
import { useState } from 'react';
import { ActionGroup, Item } from '@adobe/react-spectrum';
import { calendarFileUrl, useCalendar } from '../api/chatQueries';
import { CalendarGrid } from '../ui/CalendarGrid';
import { CiteChip } from './CiteChip';
import styles from './CalendarBlock.module.css';

/** The calendar `calendarId` of the bid. */
export function CalendarBlock({ bid, calendarId }: { bid: string; calendarId: string }) {
  const q = useCalendar(bid, calendarId);
  const [view, setView] = useState<'list' | 'month'>('list');
  if (q.isPending) return <p className={styles.muted}>Loading the calendar…</p>;
  if (!q.data) return <p className={styles.muted}>This calendar is not available.</p>;
  const c = q.data;
  const dropped = c.dropped.length;
  return (
    <figure className={styles.calendar} aria-label={`Calendar: ${c.title}`}>
      <figcaption className={styles.title}>{c.title}</figcaption>
      <ActionGroup aria-label="Calendar view" selectionMode="single" disallowEmptySelection density="compact" selectedKeys={[view]}
        onSelectionChange={(k) => { const v = [...k][0]; if (v === 'list' || v === 'month') setView(v); }}>
        <Item key="list">List</Item>
        <Item key="month">Month</Item>
      </ActionGroup>
      {view === 'month' ? <CalendarGrid events={c.events} cite={(e) => <CiteChip bid={bid} id={e.fact_id} />} /> : (
      <ul className={styles.events}>
        {c.events.map((e) => (
          <li key={`${e.fact_id}-${e.name}`} className={styles.event}>
            <span className={styles.when}>{e.estimated ? `about ${e.label}` : e.time ? `${e.label}, ${e.time}` : e.label}</span>
            <span>
              {e.name} <CiteChip bid={bid} id={e.fact_id} />
              {e.estimated && <span className={styles.counted}> Estimated: {e.offset} after {e.after}</span>}
            </span>
          </li>
        ))}
      </ul>
      )}
      <a className={styles.download} href={calendarFileUrl(bid, c.id)} download>Download calendar</a>
      <p className={styles.note}>
        Opens in Outlook, Google Calendar and Apple Calendar.{c.events.some((e) => e.time) && ' Times are as the document states them, with no time zone.'}
        {c.events.some((e) => e.estimated) && ' Estimated dates are counted from the time their fact gives after another event.'}
      </p>
      {dropped > 0 && (
        <details className={styles.dropped}>
          <summary>{dropped} {dropped === 1 ? 'date' : 'dates'} left out</summary>
          <ul>{c.dropped.map((d) => <li key={d}>{d}</li>)}</ul>
        </details>
      )}
    </figure>
  );
}
