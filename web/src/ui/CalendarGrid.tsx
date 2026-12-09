// The calendar's events as month grids, Monday first: one table per month, each day with its number and the events on it.
import type { ReactNode } from 'react';
import { monthGrids } from '../lib/calendarView';
import styles from './CalendarGrid.module.css';

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

/** One grid per month the events span. `cite` draws what follows an event's title (the fact it comes from). */
export function CalendarGrid<T extends { date: string; name: string; estimated?: boolean }>({ events, cite }: { events: T[]; cite?: (e: T) => ReactNode }) {
  const grids = monthGrids(events);
  if (grids.length === 0) return <p>No event has a date to place on a month.</p>;
  return (
    <div>
      {grids.map((g) => (
        <section key={g.key} className={styles.month} aria-label={g.label}>
          <h4 className={styles.heading}>{g.label}</h4>
          <table className={styles.grid} aria-label={`${g.label} calendar`}>
            <thead><tr>{WEEKDAYS.map((w) => <th key={w} scope="col">{w}</th>)}</tr></thead>
            <tbody>
              {g.weeks.map((week) => (
                <tr key={week[0].date}>
                  {week.map((d) => (
                    <td key={d.date} className={`${styles.cell} ${d.inMonth ? '' : styles.outside}`}>
                      <span className={styles.day}>{d.day}{!d.inMonth && <span className={styles.hidden}> (other month)</span>}</span>
                      {d.inMonth && d.events.length > 0 && (
                        <ul className={styles.events}>
                          {d.events.map((e, i) => <li key={`${e.name}-${i}`} className={`${styles.event} ${e.estimated ? styles.estimated : ''}`}>{e.name}{e.estimated && ' (estimated)'} {cite?.(e)}</li>)}
                        </ul>
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ))}
    </div>
  );
}
