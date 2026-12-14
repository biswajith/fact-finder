import { type Page, type Request, expect, test } from '@playwright/test';
import { addRule, clearRules, resetChat, resetHomeChat } from './helpers';

// The role picked under "Acting as" goes with every chat message (the server tells the model which conflicts are the user's), and "no role"
// goes as an empty string. Both chats: the bid's (Durham, "Ask in chat" on the Facts page) and the Bids-page chat. The answers are scripted.

const ROLE = 'VP of Sales';
const BID_QUESTION = 'Did the RFP specify an outline?';
const HOME_QUESTION = 'Which narrative proposals do we have?';

test.beforeEach(async ({ request }) => {
  await clearRules(request);
  await addRule(request, { name: 'Contract length', words: 'Initial contract terms run at most two years.', approver: ROLE });
  await resetChat(request, 'durham');
  await resetHomeChat(request);
});

test.afterEach(async ({ request }) => {
  await clearRules(request);
  await resetChat(request, 'durham');
  await resetHomeChat(request);
});

async function actAs(page: Page, role: string): Promise<void> {
  await page.getByRole('button', { name: /Acting as/ }).click();
  await page.getByRole('option', { name: role }).click();
  await expect(page.getByRole('button', { name: /Acting as/ })).toContainText(role);
}

/** The body of the chat message the page posts to `url` when `send` runs. */
async function posted(page: Page, url: string, send: () => Promise<void>): Promise<Record<string, unknown>> {
  const sent = page.waitForRequest((r: Request) => r.method() === 'POST' && new URL(r.url()).pathname === url);
  await send();
  return (await sent).postDataJSON() as Record<string, unknown>;
}

async function askInBid(page: Page, role?: string): Promise<() => Promise<void>> {
  await page.goto('/bids/durham/facts');
  if (role) await actAs(page, role);
  await page.getByRole('button', { name: 'Ask in chat' }).click();
  const chat = page.getByRole('complementary', { name: 'Chat' });
  return async () => {
    await chat.getByRole('textbox', { name: 'Message' }).fill(BID_QUESTION);
    await chat.getByRole('button', { name: 'Send' }).click();
  };
}

test('a bid chat message carries the role picked under Acting as', async ({ page }) => {
  const send = await askInBid(page, ROLE);
  const body = await posted(page, '/api/bids/durham/chat', send);
  expect(body).toMatchObject({ message: BID_QUESTION, acting_as: ROLE });
  await expect(page.getByRole('complementary', { name: 'Chat' }).getByText('Proposal Format lists ten items')).toBeVisible();
});

test('a bid chat message with no role carries an empty role', async ({ page }) => {
  const send = await askInBid(page);
  await expect(page.getByRole('button', { name: /Acting as/ })).not.toContainText(ROLE);
  const body = await posted(page, '/api/bids/durham/chat', send);
  expect(body).toMatchObject({ message: BID_QUESTION, acting_as: '' });
  await expect(page.getByRole('complementary', { name: 'Chat' }).getByText('Proposal Format lists ten items')).toBeVisible();
});

test('a Bids-page chat message carries the role, then none once the role is dropped', async ({ page }) => {
  await page.goto('/');
  await actAs(page, ROLE);
  const box = page.getByRole('textbox', { name: 'Ask the assistant' });
  await box.fill(HOME_QUESTION);
  const withRole = await posted(page, '/api/chat', () => page.getByRole('button', { name: 'Send' }).click());
  expect(withRole).toMatchObject({ message: HOME_QUESTION, context: [], acting_as: ROLE });
  const chat = page.getByRole('complementary', { name: 'Chat' });
  await expect(chat.getByText('You have two narrative proposals: Durham and Harbor.')).toBeVisible();

  await page.getByRole('button', { name: /Acting as/ }).click();
  await page.getByRole('option', { name: 'No role' }).click();
  await expect(page.getByRole('button', { name: /Acting as/ })).not.toContainText(ROLE);
  await chat.getByRole('textbox', { name: 'Message' }).fill(HOME_QUESTION);
  const without = await posted(page, '/api/chat', () => chat.getByRole('button', { name: 'Send', exact: true }).click());
  expect(without).toMatchObject({ message: HOME_QUESTION, acting_as: '' });
});
