import { type APIRequestContext, type Page, expect, test } from '@playwright/test';
import { addRule, clearRules, makeReadBid } from './helpers';

// A company-rule conflict is an ordinary conflict card with the rule beside the buyer's words (docs/company-rules-plan.md, step 3). The
// bid is a copy of the small made-up one, checked against the rules by the scripted model (web/e2e/server.py: a statement breaks a rule when
// it holds a word of five letters or more of the rule's name). The rules are one list for every bid, so each test starts and ends with none.

const BID = 'rule-card';
const TITLE = 'A contract length term in d1 p.1; our rule: a contract length within our rule';
const WORDS = 'Initial contract terms run at most two years.';
const TERM = 'The initial contract term is three years, with two one-year renewal options.';

interface Conflict { id: string; origin: string; title: string; status: string; resolution: { label: string; acting_as?: string } | null }

async function checkedBid(request: APIRequestContext): Promise<string> {
  await clearRules(request);
  await makeReadBid(request, BID, 'Rule card');
  const id = await addRule(request, { name: 'Contract length', words: WORDS, approver: 'VP of Sales' });
  const res = await request.post(`/api/bids/${BID}/policy/check`);
  expect(res.ok(), 'checking the bid against the rules').toBeTruthy();
  return id;
}

const conflictsOf = async (request: APIRequestContext): Promise<Conflict[]> => (await (await request.get(`/api/bids/${BID}/conflicts`)).json()) as Conflict[];

const card = (page: Page) => page.getByRole('article', { name: TITLE });

test.afterEach(async ({ request }) => {
  await clearRules(request);
});

test('the card shows the buyer\'s words, our rule with a link to edit it, and who approves', async ({ page, request }) => {
  const rule = await checkedBid(request);
  await page.goto(`/bids/${BID}/conflicts?origin=policy`);
  await expect(card(page).getByText('Company rule · Contract length')).toBeVisible();
  await expect(card(page).getByRole('region', { name: 'Read it in the documents' })).toContainText(TERM);
  const ours = card(page).getByRole('region', { name: 'Our company rule' });
  await expect(ours).toContainText(WORDS);
  await expect(ours).toContainText('VP of Sales approves an exception to this rule');
  await expect(ours.getByRole('link', { name: 'edit rule' })).toHaveAttribute('href', `/company-rules?rule=${rule}`);
  await expect(card(page).getByRole('group', { name: 'Do we accept this, beyond our company rule?' }).getByRole('button'))
    .toHaveText([/Approved by VP of Sales: accept a contract length term in d1 p.1/, /Declined by VP of Sales: offer a contract length within our rule/, /Settle it in your words/, /Not a real conflict/, /Ask the buyer/]);
});

test('approving as a role records who and when on the card', async ({ page, request }) => {
  await checkedBid(request);
  await page.goto('/');
  await page.getByRole('button', { name: /Acting as/ }).click();
  await page.getByRole('option', { name: 'VP of Sales' }).click();
  await expect(page.getByRole('button', { name: /Acting as/ })).toContainText('VP of Sales');
  await page.goto(`/bids/${BID}/conflicts?origin=policy&status=open`);
  await card(page).getByRole('button', { name: /^Approved by VP of Sales/ }).click();
  await expect(card(page)).toHaveCount(0); // it left the open list
  await page.goto(`/bids/${BID}/conflicts?origin=policy&status=resolved`);
  await expect(card(page)).toContainText('Settled: Approved by VP of Sales: accept a contract length term in d1 p.1');
  await expect(card(page)).toContainText(/acting as VP of Sales · \d{1,2} \w{3} \d{4}/);
  const got = (await conflictsOf(request)).find((x) => x.title === TITLE);
  expect(got?.resolution).toMatchObject({ label: 'Approved by VP of Sales: accept a contract length term in d1 p.1', acting_as: 'VP of Sales' });
});

test('a rule with no exceptions offers "Follow our rule" and no approval', async ({ page, request }) => {
  await checkedBid(request);
  await addRule(request, { name: 'Renewal options', words: 'We never agree to renewal options.', approver: '', no_exceptions: true });
  expect((await request.post(`/api/bids/${BID}/policy/check`)).ok()).toBeTruthy();
  const title = 'A renewal options term in d1 p.1; our rule: a renewal options within our rule';
  await page.goto(`/bids/${BID}/conflicts?origin=policy`);
  await page.getByRole('button', { name: new RegExp(title) }).click();
  const open = page.getByRole('article', { name: title });
  await expect(open.getByRole('region', { name: 'Our company rule' })).toContainText('This rule has no exceptions');
  await expect(open.getByRole('group', { name: 'Do we accept this, beyond our company rule?' }).getByRole('button'))
    .toHaveText([/Follow our rule: offer a renewal options within our rule/, /Settle it in your words/, /Not a real conflict/, /Ask the buyer/]);
  await expect(open.getByRole('button', { name: /Approved by/ })).toHaveCount(0);
});

test('editing a rule\'s words shows the banner, and "Check again" clears it', async ({ page, request }) => {
  const rule = await checkedBid(request);
  await page.goto(`/bids/${BID}/conflicts?origin=policy`);
  await expect(card(page)).toBeVisible();
  await expect(page.getByText('The company rules changed after this bid was checked')).toHaveCount(0);
  const changed = await request.put(`/api/company/rules/${rule}`, { data: { name: 'Contract length', words: 'Initial contract terms run at most one year.', approver: 'VP of Sales', no_exceptions: false, on: true } });
  expect(changed.ok()).toBeTruthy();
  await page.goto(`/bids/${BID}/conflicts?origin=policy`);
  await expect(page.getByText('The company rules changed after this bid was checked')).toBeVisible();
  await expect(card(page).getByRole('region', { name: 'Our company rule' })).toContainText(WORDS); // still the words it was checked against
  await page.getByRole('button', { name: 'Check again' }).click();
  await expect(card(page).getByRole('region', { name: 'Our company rule' })).toContainText('Initial contract terms run at most one year.');
  await expect(page.getByText('The company rules changed after this bid was checked')).toHaveCount(0);
});

test('a refused check shows the server\'s sentence and keeps the banner', async ({ page, request }) => {
  const rule = await checkedBid(request);
  const changed = await request.put(`/api/company/rules/${rule}`, { data: { name: 'Contract length', words: 'Initial contract terms run at most one year.', approver: 'VP of Sales', no_exceptions: false, on: true } });
  expect(changed.ok()).toBeTruthy();
  await page.route(`**/api/bids/${BID}/policy/check`, (route) => route.fulfill({ status: 400, json: { detail: "No model key is set, so the company rules can't be checked" } }));
  await page.goto(`/bids/${BID}/conflicts?origin=policy`);
  await page.getByRole('button', { name: 'Check again' }).click();
  await expect(page.getByText("No model key is set, so the company rules can't be checked")).toBeVisible();
  await expect(page.getByRole('button', { name: 'Check again' })).toBeEnabled();
});

test('the origin filter "Company rule" lists only these conflicts', async ({ page, request }) => {
  await checkedBid(request);
  const all = await conflictsOf(request);
  const some = all.filter((x) => x.origin === 'policy');
  expect(all.length).toBeGreaterThan(some.length); // the bid has conflicts of other origins too
  await page.goto(`/bids/${BID}/conflicts`);
  const rows = page.getByRole('navigation', { name: 'Conflicts' }).getByRole('listitem');
  await expect(rows).toHaveCount(all.filter((x) => x.status === 'open').length);
  await page.getByRole('button', { name: /Where it came from/ }).click();
  await page.getByRole('option', { name: `Company rule (${some.length})` }).click();
  await expect(rows).toHaveCount(some.length);
  await expect(rows).toHaveText(some.map((x) => new RegExp(`${x.title}.*Company rule · open`)));
});

test('an open company-rule conflict is counted on the Overview\'s "Needs your answer" strip, which links to the Conflicts page', async ({ page, request }) => {
  await checkedBid(request);
  const open = (await conflictsOf(request)).filter((x) => x.status === 'open');
  await page.goto(`/bids/${BID}`);
  const strip = page.getByRole('region', { name: 'Needs your answer' });
  await expect(strip.getByRole('heading', { name: `Needs your answer (${open.length})` })).toBeVisible();
  await strip.getByRole('link', { name: 'Answer them on the Conflicts page' }).click();
  await expect(page).toHaveURL(`/bids/${BID}/conflicts`);
  await expect(page.getByRole('navigation', { name: 'Conflicts' }).getByRole('listitem').filter({ hasText: TITLE })).toHaveCount(1);
});
