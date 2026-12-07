import { expect, test } from '@playwright/test';
import { askChat, resetChat } from './helpers';

// A yes/no question about the documents is answered in a sentence with a button under it (DECISIONS 9.43). The scripted chat
// (server.py) answers "Did the RFP specify an outline?" with a sentence and [[more:Show the ten items]]; the click sends the label.

const BUTTON = 'Show the ten items';

test.beforeEach(async ({ request }) => {
  await resetChat(request, 'durham');
});

test.afterEach(async ({ request }) => {
  await resetChat(request, 'durham');
});

test('the answer has a button under it; a click sends its label as the next message and the old button goes', async ({ page }) => {
  const chat = await askChat(page, 'Did the RFP specify an outline?');
  const log = chat.getByRole('log');
  await expect(log.getByText('Yes: Proposal Format lists ten items the proposal must contain.')).toBeVisible();
  await expect(log.getByText('[[more:')).toHaveCount(0);
  await log.getByRole('button', { name: BUTTON }).click();

  await expect(log.getByText('The ten items are listed in Proposal Format.')).toBeVisible();
  await expect(log.getByRole('button', { name: BUTTON })).toHaveCount(0);
  await expect(log.getByText(BUTTON)).toBeVisible(); // the customer's message
});
