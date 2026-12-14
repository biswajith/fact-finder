import { expect, test } from '@playwright/test';
import { askChat, resetChat, undoValue } from './helpers';

// The chat asks with choices (DECISIONS 9.40): a card of buttons under the reply, and a click that sends the choice. The scripted
// chat is in server.py (`scripted_chat`): "Move the date to 2 January 2027" is refused as Ambiguous and the model asks with the
// seven keys of Durham that end in .date; "Change the duration to 20 minutes" is refused and the model writes prose, so code asks.

const QUESTION = 'Which of these dates do you mean?';
const GO_LIVE = 'Payroll go live date: 2026-01-01';

test.beforeEach(async ({ request }) => {
  await resetChat(request, 'durham');
});

test.afterEach(async ({ request }) => {
  await resetChat(request, 'durham'); // undo the chat's change: Durham is left as it was
  await undoValue(request, 'durham', 'payroll.go-live.date');
  await undoValue(request, 'durham', 'award.date');
  await undoValue(request, 'durham', 'presentation.duration');
});

test('the card has one button for each date the refusal listed, with its value, and "Something else"', async ({ page }) => {
  const chat = await askChat(page, 'Move the date to 2 January 2027');
  const card = chat.getByRole('group', { name: QUESTION });
  await expect(card.getByRole('button')).toHaveCount(8);
  await expect(card.getByRole('button', { name: 'Award date: estimated 90 days after the previous step (2.6. Schedule of Events)' })).toBeEnabled();
  await expect(card.getByRole('button', { name: 'Briefing call date: 2024-07-24 (Activity)' })).toBeEnabled();
  await expect(card.getByRole('button', { name: 'Final partner recommendation date: estimated 30 days after the previous step' })).toBeEnabled();
  await expect(card.getByRole('button', { name: 'Meeting date: 2024-07-24 14:00 ET' })).toBeEnabled();
  await expect(card.getByRole('button', { name: GO_LIVE })).toBeEnabled();
  await expect(card.getByRole('button', { name: 'Presentation date: 2024-09-16 (Activity)' })).toBeEnabled();
  await expect(card.getByRole('button', { name: 'Presentations date: week of 2024-09-16' })).toBeEnabled();
  await expect(card.getByRole('button', { name: 'Something else' })).toBeEnabled();
  // each button is described by the text it comes from
  await expect(card.getByRole('button', { name: 'Briefing call date: 2024-07-24 (Activity)' })).toHaveAccessibleDescription(/\w/);
});

test('a click sends the choice, the date it names changes, and the card shows it picked with its buttons off', async ({ page, request }) => {
  const chat = await askChat(page, 'Move the date to 2 January 2027');
  const card = chat.getByRole('group', { name: QUESTION });
  const asked = (await (await request.get('/api/bids/durham/chat')).json()) as { ask: { ask_id: string } | null }[];
  const askId = asked[asked.length - 1].ask?.ask_id;
  expect(askId, 'the stored reply carries the card').toBeTruthy();

  const sent = page.waitForRequest((r) => r.method() === 'POST' && r.url().endsWith('/api/bids/durham/chat'));
  await card.getByRole('button', { name: GO_LIVE }).click();
  expect((await sent).postDataJSON()).toEqual({ message: GO_LIVE, acting_as: '', choice: { ask_id: askId, option: 'payroll.go-live.date' } });

  await expect(chat.getByText('The payroll go-live date is now 2027-01-02.')).toBeVisible();
  const { values } = (await (await request.get('/api/bids/durham/values')).json()) as { values: { key: string; value: string }[] };
  expect(values.find((v) => v.key === 'payroll.go-live.date')?.value).toBe('2027-01-02');
  expect(values.find((v) => v.key === 'award.date')?.value).not.toContain('2027');

  await expect(card.getByRole('button', { name: GO_LIVE, pressed: true })).toBeDisabled();
  await expect(card.getByRole('button', { name: 'Award date', pressed: false })).toBeDisabled();
  await expect(card.getByRole('button', { name: 'Something else' })).toBeDisabled();
  await expect(card.getByRole('button', { pressed: true })).toHaveCount(1);
  await expect(card.getByText('Picked')).toHaveCount(1);
});

test('"Something else" shows a field, Send sends the typed words as the customer\'s message, and an empty field cannot be sent', async ({ page, request }) => {
  const chat = await askChat(page, 'Move the date to 2 January 2027');
  const card = chat.getByRole('group', { name: QUESTION });
  await expect(card.getByRole('button', { name: GO_LIVE })).toBeEnabled();
  await expect(card.getByRole('textbox', { name: 'Your own answer' })).toHaveCount(0);

  await card.getByRole('button', { name: 'Something else' }).click();
  const field = card.getByRole('textbox', { name: 'Your own answer' });
  await expect(field).toBeFocused();
  await expect(card.getByRole('button', { name: 'Send' })).toBeDisabled();
  await field.fill('When is go-live?');
  const sent = page.waitForRequest((r) => r.method() === 'POST' && r.url().endsWith('/api/bids/durham/chat'));
  await card.getByRole('button', { name: 'Send' }).click();
  expect((await sent).postDataJSON()).toEqual({ message: 'When is go-live?', acting_as: '' });

  await expect(chat.getByRole('log').getByText('When is go-live?', { exact: true })).toBeVisible();
  await expect(card.getByRole('button', { name: GO_LIVE })).toBeDisabled(); // the question has been answered in words: its rows are off
  expect(await (await request.get('/api/bids/durham/chat')).json()).toHaveLength(4);
});

test('the keys 1 to 9 pick a row of the card and Down moves between its rows', async ({ page }) => {
  const chat = await askChat(page, 'Move the date to 2 January 2027');
  const card = chat.getByRole('group', { name: QUESTION });
  await card.getByRole('button', { name: 'Award date: estimated 90 days after the previous step (2.6. Schedule of Events)' }).focus();
  await page.keyboard.press('ArrowDown');
  await expect(card.getByRole('button', { name: 'Briefing call date: 2024-07-24 (Activity)' })).toBeFocused();
  await page.keyboard.press('8'); // the eighth row is "Something else"
  await expect(card.getByRole('textbox', { name: 'Your own answer' })).toBeFocused();
});

test('when the model only wrote prose after the refusal, the card is code\'s, and the prose is not what stays', async ({ page }) => {
  const chat = await askChat(page, 'Change the duration to 20 minutes');
  const card = chat.getByRole('group', { name: 'Which value did you mean to change?' });
  await expect(card.getByRole('button', { name: 'Presentation duration: 3 hours' })).toBeEnabled();
  await expect(card.getByRole('button', { name: 'Scripted scenarios duration: 90 minutes' })).toBeEnabled();
  await expect(card.getByRole('button', { name: 'Something else' })).toBeEnabled();
  await expect(chat.getByText('I could not tell which duration you mean')).toHaveCount(0);

  await page.reload(); // the stored message is the same
  await expect(chat.getByRole('group', { name: 'Which value did you mean to change?' }).getByRole('button')).toHaveCount(3);
  await expect(chat.getByText('I could not tell which duration you mean')).toHaveCount(0);
});
