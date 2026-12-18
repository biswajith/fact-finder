import { type APIRequestContext, type Page, expect, test } from '@playwright/test';
import { addRule, clearRules, makeReadBid, removeBid } from './helpers';

// The approver's list in the Bids-page chat (docs/company-rules-plan.md, step 4): the app, not the model, writes how many exceptions wait for the
// role in "Acting as" and shows each as the card of the Conflicts page. Two copies of the small made-up bid are checked against two rules
// (scripted model, web/e2e/server.py: a statement breaks a rule when it holds a word of five letters or more of the rule's name): the VP of Sales
// approves "Contract length" (the RFP's term and the call's plan: 2 cards in each bid), the CFO "References count" (the addendum's: 1 in each).

const ONE = { id: 'approvals-one', name: 'Approvals one' };
const TWO = { id: 'approvals-two', name: 'Approvals two' };
const TERM = 'A contract length term in d1 p.1; our rule: a contract length within our rule';
const REFERENCES = 'A references count term in d2 p.1; our rule: a references count within our rule';

async function setUp(request: APIRequestContext): Promise<void> {
  await clearRules(request);
  await addRule(request, { name: 'Contract length', words: 'Initial contract terms run at most two years.', approver: 'VP of Sales' });
  await addRule(request, { name: 'References count', words: 'We never promise more than two customer references.', approver: 'CFO' });
  for (const bid of [ONE, TWO]) {
    await makeReadBid(request, bid.id, bid.name);
    expect((await request.post(`/api/bids/${bid.id}/policy/check`)).ok(), `checking ${bid.name} against the rules`).toBeTruthy();
  }
}

test.beforeEach(async ({ request }) => {
  await setUp(request);
});

test.afterEach(async ({ request }) => {
  await clearRules(request);
  for (const bid of [ONE, TWO]) await removeBid(request, bid.id);
});

const chat = (page: Page) => page.getByRole('complementary', { name: 'Chat' });
const fromApp = (page: Page) => chat(page).getByRole('region', { name: 'From the app' });
const inBid = (page: Page, name: string) => fromApp(page).getByRole('listitem').filter({ hasText: name });

async function actAs(page: Page, role: string): Promise<void> {
  await page.getByRole('button', { name: /Acting as/ }).click();
  await page.getByRole('option', { name: role }).click();
  await expect(page.getByRole('button', { name: /Acting as/ })).toContainText(role);
}

test('with no role the app says how to pick one; a role shows its count and the cards of every bid', async ({ page }) => {
  await page.goto('/bids?chat=1');
  await expect(fromApp(page)).toContainText("Pick a role under Acting as and I'll show the exceptions waiting for that role.");
  await expect(fromApp(page).getByRole('article')).toHaveCount(0);
  await actAs(page, 'VP of Sales');
  await expect(fromApp(page)).toContainText('You have 4 exceptions to approve across 2 bids.');
  await expect(fromApp(page).getByRole('article')).toHaveCount(4);
  for (const bid of [ONE, TWO]) {
    await expect(inBid(page, bid.name).getByRole('article', { name: TERM })).toBeVisible();
    await expect(inBid(page, bid.name).getByRole('link', { name: 'Open in Conflicts' }).first()).toHaveAttribute('href', new RegExp(`^/bids/${bid.id}/conflicts\\?id=`));
  }
});

test('approving a card as the role takes it off the list and the count drops', async ({ page, request }) => {
  await page.goto('/bids?chat=1');
  await actAs(page, 'VP of Sales');
  await expect(fromApp(page)).toContainText('You have 4 exceptions to approve across 2 bids.');
  await inBid(page, ONE.name).getByRole('article', { name: TERM }).getByRole('button', { name: /^Approved by VP of Sales/ }).click();
  await expect(fromApp(page)).toContainText('You have 3 exceptions to approve across 2 bids.');
  await expect(inBid(page, ONE.name).getByRole('article', { name: TERM })).toHaveCount(0);
  await expect(inBid(page, TWO.name).getByRole('article', { name: TERM })).toBeVisible();
  const done = (await (await request.get(`/api/bids/${ONE.id}/conflicts`)).json()) as { title: string; resolution: { label: string; acting_as?: string } | null }[];
  expect(done.find((c) => c.title === TERM)?.resolution).toMatchObject({ label: 'Approved by VP of Sales: accept a contract length term in d1 p.1', acting_as: 'VP of Sales' });
});

test('switching the role shows the other role\'s list, and a role with nothing waiting says so', async ({ page }) => {
  await page.goto('/bids?chat=1');
  await actAs(page, 'VP of Sales');
  await expect(fromApp(page)).toContainText('You have 4 exceptions to approve across 2 bids.');
  await actAs(page, 'CFO');
  await expect(fromApp(page)).toContainText('You have 2 exceptions to approve across 2 bids.');
  await expect(fromApp(page).getByRole('article')).toHaveCount(2);
  await expect(fromApp(page).getByRole('article', { name: TERM })).toHaveCount(0);
  await expect(inBid(page, ONE.name).getByRole('article', { name: REFERENCES })).toBeVisible();
  await inBid(page, TWO.name).getByRole('article').getByRole('button', { name: /^Declined by CFO/ }).click();
  await expect(fromApp(page)).toContainText('You have 1 exception to approve across 1 bid.');
  await inBid(page, ONE.name).getByRole('article').getByRole('button', { name: /^Approved by CFO/ }).click();
  await expect(fromApp(page)).toContainText('Nothing is waiting for the CFO.');
  await expect(fromApp(page).getByRole('article')).toHaveCount(0);
});

test('the Bids table has a "For you" column only while a role is picked, with that role\'s count in each row', async ({ page }) => {
  await page.goto('/bids');
  const table = page.getByRole('table', { name: 'Bids' });
  await expect(table.getByRole('row', { name: ONE.name })).toBeVisible();
  await expect(table.getByRole('columnheader', { name: 'For you' })).toHaveCount(0);
  await actAs(page, 'VP of Sales');
  await expect(table.getByRole('columnheader', { name: 'For you' })).toBeVisible();
  for (const bid of [ONE, TWO]) await expect(table.getByRole('row', { name: bid.name }).getByRole('cell', { name: '2 to approve' })).toBeVisible();
  await actAs(page, 'CFO');
  for (const bid of [ONE, TWO]) await expect(table.getByRole('row', { name: bid.name }).getByRole('cell', { name: '1 to approve' })).toBeVisible();
  await page.getByRole('button', { name: /Acting as/ }).click();
  await page.getByRole('option', { name: 'No role' }).click();
  await expect(table.getByRole('columnheader', { name: 'For you' })).toHaveCount(0);
});

// "Cards on bids" in a rule's detail on the Company rules page: every bid where the rule has a card, with the card's state.

async function ruleId(request: APIRequestContext, name: string): Promise<string> {
  const stored = (await (await request.get('/api/company/rules')).json()) as { rules: { id: string; name: string }[] };
  const found = stored.rules.find((r) => r.name === name);
  expect(found, `the rule ${name}`).toBeDefined();
  return found?.id ?? '';
}

const cardsOnBids = (page: Page) => page.getByRole('region', { name: 'Rule' }).getByRole('region', { name: 'Cards on bids' });

test('a rule\'s detail lists the bids where it has a card, with the state; answering a card changes it', async ({ page, request }) => {
  await page.goto(`/company-rules?rule=${await ruleId(request, 'References count')}`);
  await expect(cardsOnBids(page).getByRole('link', { name: `${ONE.name}: open` })).toBeVisible();
  await expect(cardsOnBids(page).getByRole('link', { name: `${TWO.name}: open` })).toBeVisible();
  await expect(cardsOnBids(page).getByRole('link', { name: `${ONE.name}: open` })).toHaveAttribute('href', new RegExp(`^/bids/${ONE.id}/conflicts\\?id=`));

  const cards = (await (await request.get(`/api/bids/${ONE.id}/conflicts`)).json()) as { id: string; title: string }[];
  const mine = cards.find((c) => c.title === REFERENCES);
  expect(mine, 'the references card of the first bid').toBeDefined();
  const answered = await request.post(`/api/bids/${ONE.id}/conflicts/${mine?.id}/answer`, { data: { options: [0], acting_as: 'CFO' } });
  expect(answered.ok()).toBeTruthy();
  await page.reload();
  await expect(cardsOnBids(page).getByRole('link', { name: `${ONE.name}: approved by CFO` })).toBeVisible();
  await expect(cardsOnBids(page).getByRole('link', { name: `${TWO.name}: open` })).toBeVisible();
});

test('a rule with no card on any bid says "None yet."', async ({ page, request }) => {
  const id = await addRule(request, { name: 'Travel costs', words: 'Travel is charged at cost.', approver: 'CFO' });
  await page.goto(`/company-rules?rule=${id}`);
  await expect(cardsOnBids(page)).toContainText('None yet.');
  await expect(cardsOnBids(page).getByRole('link')).toHaveCount(0);
});
