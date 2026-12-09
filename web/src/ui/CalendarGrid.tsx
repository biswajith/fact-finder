// The events of a calendar as month tables: one table for each month, weeks starting on Monday, the days of neighbouring months shaded.
import type { ReactNode } from 'react';
import { monthGrids, type GridEvent } from '../lib/calendarView';
import styles from './CalendarGrid.module.css';

const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];

export interface CalendarGridEvent extends GridEvent { name: string; estimated?: boolean }

/** The events (those with a valid `YYYY-MM-DD` date) as month tables; `cite` renders what follows an event's title, such as a citation chip. */
export function CalendarGrid<E extends CalendarGridEvent>({ events, cite }: { events: E[]; cite?: (e: E) => ReactNode }) {
  const grids = monthGrids(events);
  if (grids.length === 0) return <p className={styles.estimated}>No event has a date to show on a month grid.</p>;
  return (
    <div className={styles.months}>
      {grids.map((g) => {
        const title = `${MONTHS[g.month - 1]} ${g.year}`;
        return (
          <section key={g.key} className={styles.month} aria-label={title}>
            <h4 className={styles.heading}>{title}</h4>
            <table className={styles.table} aria-label={title}>
              <thead>
                <tr>{WEEKDAYS.map((d) => <th key={d} scope="col" abbr={d.slice(0, 3)}>{d.slice(0, 3)}</th>)}</tr>
              </thead>
              <tbody>
                {g.weeks.map((w) => (
                  <tr key={w[0].date}>
                    {w.map((d) => (
                      <td key={d.date} className={d.inMonth ? undefined : styles.outside}>
                        <span className={styles.day}>{d.day}</span>
                        {d.events.length > 0 && (
                          <ul className={styles.events}>
                            {d.events.map((e) => (
                              <li key={e.name} className={styles.event}>
                                {e.name}{e.estimated && <span className={styles.estimated}> (estimated)</span>}
                                {cite && <> {cite(e)}</>}
                              </li>
                            ))}
                          </ul>
                        )}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        );
      })}
    </div>
  );
}
