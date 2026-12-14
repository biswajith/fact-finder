import { type Locator, type Page, expect, test } from '@playwright/test';
import { makeBid, removeBid, resetChat, resetHomeChat } from './helpers';

// The Bids-page chat (the assistant docked beside Home and Bids): its own conversation over 0 to 5 bids, read only. The answers are scripted in
// e2e/server.py (`scripted_chat`): the lookups of each bid in context, then one answer that cites its bid.

const LIMIT_BIDS = ['limit-1', 'limit-2', 'limit-3', 'limit-4', 'limit-5', 'limit-6'];

test.beforeEach(async ({ request }) => {
  await resetHomeChat(request);
});

test.afterEach(async ({ request }) => {
  await resetHomeChat(request);
  for (const slug of LIMIT_BIDS) await removeBid(request, slug);
});

const dock = (page: Page) => page.getByRole('complementary', { name: 'Chat' });
const chips = (where: Page | Locator) => where.getByRole('group', { name: 'Narrative proposals in this chat' });

/** Asks about Durham from the Bids list (its Ask button), as a person would, and returns the open chat. */
async function askAboutDurham(page: Page): Promise<Locator> {
  await page.goto('/bids');
  await page.getByRole('row', { name: 'Durham', exact: true }).getByRole('button', { name: 'Ask about Durham' }).click();
  const chat = dock(page);
  await expect(chips(chat).getByLabel('Durham in the chat')).toBeVisible();
  return chat;
}

async function send(chat: Locator, message: string): Promise<void> {
  await chat.getByRole('textbox', { name: 'Message' }).fill(message);
  await chat.getByRole('button', { name: 'Send', exact: true }).click();
}

test('a question about all the bids is answered from the portfolio, with its lookup in a work line', async ({ page, request }) => {
  await page.goto('/');
  await page.getByRole('textbox', { name: 'Ask the assistant' }).fill('Which narrative proposals do we have?');
  await page.getByRole('button', { name: 'Send' }).click();

  const chat = dock(page);
  await expect(chat.getByRole('heading', { name: 'Assistant' })).toBeVisible();
  await expect(chat.getByText('You have two narrative proposals: Durham and Harbor.')).toBeVisible();
  const work = chat.getByRole('button', { name: 'Looked through your narrative proposals · 1 lookup' });
  await work.click();
  await expect(chat.getByRole('list', { name: 'Lookups' }).getByRole('listitem')).toHaveText(['✓ Listed the narrative proposals']);

  const stored = (await (await request.get('/api/chat')).json()) as { role: string; context: string[] }[];
  expect(stored.map((m) => [m.role, m.context])).toEqual([['user', []], ['assistant', []]]);
});

test('a narrative proposal is added from the picker and removed again', async ({ page }) => {
  await page.goto('/');
  const bar = chips(page);
  await expect(bar).toContainText('No narrative proposal in context');
  await bar.getByRole('button', { name: 'Add narrative proposal' }).click();
  const picker = page.getByRole('dialog', { name: 'Narrative proposals you can add' });
  await picker.getByRole('searchbox', { name: 'Search narrative proposals' }).fill('tidewater'); // by customer
  const list = picker.getByRole('listbox', { name: 'Narrative proposals' });
  await expect(list.getByRole('option', { name: /^Harbor/ })).toBeVisible();
  await expect(list.getByRole('option', { name: /^Durham/ })).toHaveCount(0);
  await list.getByRole('option', { name: /^Harbor/ }).click();

  await expect(picker).toHaveCount(0);
  await expect(bar.getByLabel('Harbor in the chat')).toBeVisible();
  await expect(page.getByRole('textbox', { name: 'Ask the assistant' })).toHaveAttribute('placeholder', 'Ask about Harbor, or type @ to add a narrative proposal');
  await expect(page.getByText('Looks up Harbor · read only')).toBeVisible();

  await bar.getByRole('button', { name: 'Remove Harbor from the chat' }).click();
  await expect(bar.getByLabel('Harbor in the chat')).toHaveCount(0);
  await expect(bar).toContainText('No narrative proposal in context');
});

test('typing @ opens the picker in the message box, and Enter adds the bid as a chip', async ({ page }) => {
  await page.goto('/');
  const box = page.getByRole('textbox', { name: 'Ask the assistant' });
  await box.fill('Compare @harb');
  const list = page.getByRole('listbox', { name: 'Narrative proposals to add' });
  await expect(list.getByRole('option', { name: /^Harbor/ })).toBeVisible();
  await expect(list.getByRole('option', { name: /^Durham/ })).toHaveCount(0);
  await box.press('Enter');

  await expect(chips(page).getByLabel('Harbor in the chat')).toBeVisible();
  await expect(box).toHaveValue('Compare ');
  await expect(list).toHaveCount(0);
});

test('a bid still being read is listed but cannot be added', async ({ page }) => {
  await page.route('**/api/bids', async (route) => {
    if (route.request().method() !== 'GET') return route.fallback();
    const res = await route.fetch();
    const rows = (await res.json()) as { bid_id: string }[];
    return route.fulfill({ response: res, json: rows.map((b) => (b.bid_id === 'harbor' ? { ...b, state: 'reading', reading: { done: 1, of: 3 } } : b)) });
  });
  await page.goto('/');
  await expect(page.getByRole('region', { name: 'Needs you' }).getByRole('button', { name: 'Ask about Harbor (still being read)' })).toBeDisabled();

  await chips(page).getByRole('button', { name: 'Add narrative proposal' }).click();
  const list = page.getByRole('dialog', { name: 'Narrative proposals you can add' }).getByRole('listbox', { name: 'Narrative proposals' });
  const harbor = list.getByRole('option', { name: /^Harbor/ });
  await expect(harbor).toHaveAttribute('aria-disabled', 'true');
  await expect(harbor).toContainText('Still being read');
  await expect(list.getByRole('option', { name: /^Durham/ })).toHaveAttribute('aria-disabled', 'false');

  await page.getByRole('textbox', { name: 'Ask the assistant' }).fill('@harbor');
  await expect(page.getByRole('listbox', { name: 'Narrative proposals to add' }).getByRole('option', { name: /^Harbor/ })).toHaveAttribute('aria-disabled', 'true');
  await expect(chips(page).getByLabel('Harbor in the chat')).toHaveCount(0);
});

test('a sixth narrative proposal cannot be added: the add button stops and the picker says so', async ({ page, request }) => {
  for (let n = 1; n <= 6; n++) await makeBid(request, `Limit ${n}`);
  await page.goto('/');
  const bar = chips(page);
  for (let n = 1; n <= 5; n++) {
    await bar.getByRole('button', { name: 'Add narrative proposal' }).click();
    const picker = page.getByRole('dialog', { name: 'Narrative proposals you can add' });
    await picker.getByRole('searchbox', { name: 'Search narrative proposals' }).fill(`Limit ${n}`);
    await picker.getByRole('listbox', { name: 'Narrative proposals' }).getByRole('option', { name: new RegExp(`^Limit ${n}`) }).click();
    await expect(bar.getByLabel(`Limit ${n} in the chat`)).toBeVisible();
  }
  await expect(bar.getByRole('button', { name: 'Add narrative proposal' })).toBeDisabled();
  await expect(bar.getByRole('status')).toHaveText('Up to 5 narrative proposals at once: each one adds its own lookups.');

  const box = page.getByRole('textbox', { name: 'Ask the assistant' });
  await box.fill('@limit');
  const sixth = page.getByRole('listbox', { name: 'Narrative proposals to add' }).getByRole('option', { name: /^Limit 6/ });
  await expect(sixth).toHaveAttribute('aria-disabled', 'true');
  await expect(sixth).toContainText('Up to 5 at once');
  await expect(bar.getByLabel('Limit 6 in the chat')).toHaveCount(0);

  await bar.getByRole('button', { name: 'Remove Limit 1 from the chat' }).click();
  await expect(bar.getByRole('button', { name: 'Add narrative proposal' })).toBeEnabled();
});

test('the answer about one bid cites a fact, and the cite opens that fact in its bid', async ({ page }) => {
  const chat = await askAboutDurham(page);
  await send(chat, 'When are proposals due at Durham?');
  await expect(chat.getByText("Durham's proposals are due 2024-06-10 at 2 pm ET.")).toBeVisible();
  await chat.getByRole('button', { name: 'Looked in Durham · 1 lookup' }).click();
  await expect(chat.getByRole('list', { name: 'Lookups' }).getByRole('listitem')).toHaveText(['✓ Durham: Wrote a plan']);

  const cite = chat.getByRole('link', { name: /^Open fact f_[0-9a-f]+ in Durham$/ });
  await expect(cite).toHaveAttribute('href', /^\/bids\/durham\/facts\?fact=f_[0-9a-f]+$/);
  await cite.click();
  await expect(page).toHaveURL(/\/bids\/durham\/facts\?.*fact=f_[0-9a-f]+/);
  await expect(page.getByText('Proposals due: 2024-06-10 at 2 pm ET.').first()).toBeVisible();
});

test('a change asked for here is refused, the answer points into the bid with Open Durham, and Durham is unchanged', async ({ page, request }) => {
  const before = await (await request.get('/api/bids/durham/changes')).json();
  const chat = await askAboutDurham(page);
  await send(chat, 'Change the solicitation number of Durham to RFP 99');
  await expect(chat.getByText('I cannot change anything here. Open Durham to change this.')).toBeVisible();
  await expect(chat.getByRole('button', { name: 'Looked in Durham · 2 lookups · 1 failed' })).toBeVisible();

  expect(await (await request.get('/api/bids/durham/changes')).json()).toEqual(before);
  await chat.getByRole('button', { name: 'Open Durham' }).click();
  await expect(page).toHaveURL(/\/bids\/durham\/overview/);
});

test('two bids are looked in one after the other and each cite names its bid', async ({ page }) => {
  await page.goto('/bids');
  await page.getByRole('checkbox', { name: 'Select Durham' }).check();
  await page.getByRole('checkbox', { name: 'Select Harbor' }).check();
  await page.getByRole('region', { name: 'Selected bids' }).getByRole('button', { name: 'Ask about these' }).click();
  const chat = dock(page);
  await expect(chips(chat).getByLabel('Durham in the chat')).toBeVisible();
  await expect(chips(chat).getByLabel('Harbor in the chat')).toBeVisible();

  await send(chat, 'Compare the proposal dates');
  await expect(chat.getByText('Durham is due 2024-06-10, Harbor 2027-03-19.')).toBeVisible();
  await expect(chat.getByRole('link', { name: /^Open fact f_[0-9a-f]+ in Durham$/ })).toHaveAttribute('href', /^\/bids\/durham\/facts\?fact=/);
  await expect(chat.getByRole('link', { name: /^Open fact f_[0-9a-f]+ in Harbor$/ })).toHaveAttribute('href', /^\/bids\/harbor\/facts\?fact=/);
  await chat.getByRole('button', { name: 'Looked in Harbor and Durham · 2 lookups' }).click();
  await expect(chat.getByRole('list', { name: 'Lookups' }).getByRole('listitem')).toHaveText(['✓ Harbor: Wrote a plan', '✓ Durham: Wrote a plan']);
});

test('a new topic starts at a divider when the bids in the chat change', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('textbox', { name: 'Ask the assistant' }).fill('Which narrative proposals do we have?');
  await page.getByRole('button', { name: 'Send' }).click();
  const chat = dock(page);
  await expect(chat.getByText('You have two narrative proposals: Durham and Harbor.')).toBeVisible();
  await expect(chat.getByRole('separator', { name: /^Now about/ })).toHaveCount(0);

  await chips(chat).getByRole('button', { name: 'Add narrative proposal' }).click();
  const picker = page.getByRole('dialog', { name: 'Narrative proposals you can add' });
  await picker.getByRole('listbox', { name: 'Narrative proposals' }).getByRole('option', { name: /^Durham/ }).click();
  await send(chat, 'When are proposals due at Durham?');
  await expect(chat.getByText("Durham's proposals are due 2024-06-10 at 2 pm ET.")).toBeVisible();
  await expect(chat.getByRole('separator', { name: 'Now about Durham' })).toBeVisible();

  await chips(chat).getByRole('button', { name: 'Remove Durham from the chat' }).click();
  await send(chat, 'Which narrative proposals do we have?');
  await expect(chat.getByRole('separator', { name: 'Now about all your narrative proposals' })).toBeVisible();
  await expect(chat.getByRole('separator', { name: /^Now about/ })).toHaveCount(2);
});

test('the conversation is still there after a reload, and Clear empties it', async ({ page, request }) => {
  const chat = await askAboutDurham(page);
  await send(chat, 'When are proposals due at Durham?');
  await expect(chat.getByText("Durham's proposals are due 2024-06-10 at 2 pm ET.")).toBeVisible();

  await page.reload();
  const again = dock(page);
  await expect(again.getByText('When are proposals due at Durham?')).toBeVisible();
  await expect(again.getByText("Durham's proposals are due 2024-06-10 at 2 pm ET.")).toBeVisible();

  await again.getByRole('button', { name: 'Clear' }).click();
  await expect(again.getByText("Durham's proposals are due 2024-06-10 at 2 pm ET.")).toHaveCount(0);
  await expect(again.getByRole('group', { name: 'Suggested questions' })).toBeVisible();
  expect(await (await request.get('/api/chat')).json()).toEqual([]);
});

test('inside a bid the chat is about that bid alone: its chip is locked, with no way to add or remove one', async ({ page, request }) => {
  await resetChat(request, 'durham');
  await page.goto('/bids/durham/overview');
  await page.getByRole('button', { name: 'Assistant' }).click();
  const chat = dock(page);
  await expect(chat.getByRole('group', { name: 'Narrative proposal in this chat' }).getByLabel('Durham, locked. This chat is about the bid you are in')).toBeVisible();
  await expect(chat.getByRole('button', { name: 'Add narrative proposal' })).toHaveCount(0);
  await expect(chat.getByRole('button', { name: /^Remove / })).toHaveCount(0);
});
