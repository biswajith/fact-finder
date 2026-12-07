import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { askChat, resetChat } from './helpers';

// The calendar the chat makes (DECISIONS 9.45). The scripted chat gives it three dated events, out of order, one counted 30 days
// after Proposals due, and one more whose fact names no date; the server drops that one, and the calendar says so.

const ASK = 'Give me a calendar of the procurement dates';

test('asked for a calendar, the chat lists the events in date order with their facts, marks the estimated one, and says which date it left out and why', async ({ page, request }) => {
  await resetChat(request, 'durham');
  const chat = await askChat(page, ASK);

  const calendar = chat.getByRole('figure', { name: 'Calendar: Procurement dates' });
  const events = calendar.getByRole('listitem').filter({ has: page.getByRole('link', { name: /^Open fact f_/ }) });
  await expect(events).toHaveText([
    /^Fri 10 May 2024\s*RFP issued/, // no time: the fact names two dates
    /^Fri 24 May 2024, 14:00\s*Questions due/,
    /^Mon 10 Jun 2024, 14:00\s*Proposals due/, // asked for first, listed by date
    /^about Wed 10 Jul 2024\s*Short-list.*Estimated: 30 days after Proposals due$/, // counted by the server, not given by the chat
  ]);
  await expect(events.filter({ hasText: 'Questions due' }).getByRole('link', { name: /^Open fact f_[0-9a-f]{10}$/ })).toBeVisible();
  await expect(calendar.getByRole('link', { name: 'Download calendar' })).toBeVisible();
  await expect(calendar.getByText('Opens in Outlook, Google Calendar and Apple Calendar. Times are as the document states them, with no time zone. Estimated dates are counted from the time their fact gives after another event.')).toBeVisible();

  await calendar.getByText('1 date left out').click();
  await expect(calendar.getByRole('listitem').filter({ hasText: 'Staff count' })).toHaveText('Staff count: its fact names no date');
  await expect(chat.getByText('[[calendar:', { exact: false })).toHaveCount(0); // the marker is drawn, never shown
});

test('the Download calendar link downloads an .ics file with the events the list shows', async ({ page, request }) => {
  await resetChat(request, 'durham');
  const chat = await askChat(page, ASK);

  const calendar = chat.getByRole('figure', { name: 'Calendar: Procurement dates' });
  const link = calendar.getByRole('link', { name: 'Download calendar' });
  await expect(link).toHaveAttribute('href', /^\/api\/bids\/durham\/chat\/calendars\/k_[0-9a-f]{10}\/file$/);
  const [download] = await Promise.all([page.waitForEvent('download'), link.click()]);
  expect(download.suggestedFilename()).toBe('procurement-dates.ics');

  const ics = readFileSync((await download.path())!, 'utf8');
  expect(ics.startsWith('BEGIN:VCALENDAR')).toBe(true);
  expect(ics.match(/^BEGIN:VEVENT\r?$/gm)).toHaveLength(4);
  for (const name of ['RFP issued', 'Questions due', 'Proposals due']) expect(ics).toMatch(new RegExp(`^SUMMARY:${name}\\r?$`, 'm'));
  expect(ics).toMatch(/^SUMMARY:Short-list \(estimated\)\r?$/m); // counted 30 days after Proposals due (10 Jun)
  expect(ics).toMatch(/^DTSTART;VALUE=DATE:20240710\r?$/m); // all-day, shown as about Wed 10 Jul 2024
  expect(ics).not.toContain('Staff count'); // the dropped one is not in the file
  expect(ics).toMatch(/^DTSTART;VALUE=DATE:20240510\r?$/m); // RFP issued, shown as Fri 10 May 2024
  expect(ics).toMatch(/^DTSTART:20240524T140000\r?$/m); // Questions due, shown as Fri 24 May 2024, 14:00
  expect(ics).not.toContain('VALARM');
});
