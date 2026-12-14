import { type Page, expect, test } from '@playwright/test';
import { addRule, clearRules } from './helpers';

// The Company rules page and the header's "Acting as" picker. The rules are one list for the whole company, so each test starts from an
// empty list and leaves it empty.

test.beforeEach(async ({ request }) => {
  await clearRules(request);
});

test.afterEach(async ({ request }) => {
  await clearRules(request);
});

const list = (page: Page) => page.getByRole('navigation', { name: 'Rules' });
const editor = (page: Page) => page.getByRole('region', { name: 'Rule' });

async function write(page: Page, name: string, words: string): Promise<void> {
  await editor(page).getByRole('textbox', { name: 'Name' }).fill(name);
  await editor(page).getByRole('textbox', { name: 'The rule, in plain words' }).fill(words);
}

test('a rule is added with a new approver, which the list then shows', async ({ page }) => {
  await page.goto('/company-rules');
  await expect(page.getByRole('heading', { name: 'Company rules' })).toBeVisible();
  await page.getByRole('button', { name: '+ Add rule' }).click();
  await write(page, 'Price validity', 'Prices are valid for 90 days.');
  await editor(page).getByRole('combobox', { name: 'Who approves an exception' }).fill('VP of Sales');
  await editor(page).getByRole('button', { name: 'Save' }).click();
  await expect(list(page).getByRole('button', { name: /Price validity.*Approver: VP of Sales/ })).toBeVisible();
  await expect(page).toHaveURL(/rule=r\d+/);
  await expect(page.getByText('1 rule · 1 on')).toBeVisible();
  await expect(editor(page).getByRole('textbox', { name: 'Name' })).toHaveValue('Price validity');
});

test('a second rule picks the approver from the roles already used', async ({ page, request }) => {
  await addRule(request, { name: 'Price validity', words: 'Prices are valid for 90 days.', approver: 'VP of Sales' });
  await page.goto('/company-rules');
  await page.getByRole('button', { name: '+ Add rule' }).click();
  await write(page, 'Travel', 'Travel is charged at cost.');
  await editor(page).getByRole('combobox', { name: 'Who approves an exception' }).click();
  await page.getByRole('option', { name: 'VP of Sales · 1 rule' }).click();
  await editor(page).getByRole('button', { name: 'Save' }).click();
  await expect(list(page).getByRole('button', { name: /Travel.*Approver: VP of Sales/ })).toBeVisible();
  const stored = (await (await request.get('/api/company/rules')).json()) as { approvers: { role: string; rules: number }[] };
  expect(stored.approvers).toEqual([{ role: 'VP of Sales', rules: 2 }]);
});

test('"No exceptions" switches the approver picker off and the rule shows it', async ({ page, request }) => {
  await addRule(request, { name: 'Escrow', words: 'We do not place source code in escrow.', approver: 'CFO' });
  await page.goto('/company-rules');
  const picker = editor(page).getByRole('combobox', { name: 'Who approves an exception' });
  await expect(picker).toBeEnabled();
  await editor(page).getByRole('checkbox', { name: /No exceptions/ }).check();
  await expect(picker).toBeDisabled();
  await editor(page).getByRole('button', { name: 'Save' }).click();
  await expect(list(page).getByRole('button', { name: /Escrow.*No exceptions/ })).toBeVisible();
  await expect(list(page).getByRole('button', { name: /Approver: CFO/ })).toHaveCount(0);
});

test('a rule with no approver and no "No exceptions" is refused, with the reason on the page', async ({ page }) => {
  await page.goto('/company-rules');
  await page.getByRole('button', { name: '+ Add rule' }).click();
  await write(page, 'Discounts', 'Discounts over 15% need approval.');
  await editor(page).getByRole('button', { name: 'Save' }).click();
  await expect(editor(page).getByRole('alert')).toContainText('a rule needs an approver, or no_exceptions set to true');
  await expect(list(page).getByRole('button', { name: /Discounts/ })).toHaveCount(0);
  await expect(page.getByText('0 rules · 0 on')).toBeVisible();
});

test('switching a rule off keeps it in the list, struck through, and not counted as on', async ({ page, request }) => {
  const first = await addRule(request, { name: 'Price validity', words: 'Prices are valid for 90 days.', approver: 'VP of Sales' });
  await addRule(request, { name: 'Travel', words: 'Travel is charged at cost.', approver: 'CFO' });
  await page.goto(`/company-rules?rule=${first}`);
  await expect(page.getByText('2 rules · 2 on')).toBeVisible();
  await editor(page).getByRole('switch', { name: 'Checked on every bid' }).uncheck();
  await editor(page).getByRole('button', { name: 'Save' }).click();
  await expect(list(page).getByRole('button', { name: /Price validity.*Approver: VP of Sales · off/ })).toBeVisible();
  await expect(page.getByText('2 rules · 1 on')).toBeVisible();
  await expect(list(page).getByText('Price validity')).toHaveCSS('text-decoration-line', 'line-through');
  await expect(list(page).getByText('Travel', { exact: true })).toHaveCSS('text-decoration-line', 'none');
  await expect(list(page).getByRole('button', { name: /Travel.*Approver: CFO$/ })).toBeVisible();
});

test('a rule is deleted after a confirmation, and the next one shows', async ({ page, request }) => {
  const first = await addRule(request, { name: 'Price validity', words: 'Prices are valid for 90 days.', approver: 'VP of Sales' });
  await addRule(request, { name: 'Travel', words: 'Travel is charged at cost.', approver: 'CFO' });
  await page.goto(`/company-rules?rule=${first}`);
  await editor(page).getByRole('button', { name: 'Delete' }).click();
  const confirm = page.getByRole('alertdialog', { name: 'Delete this rule?' });
  await confirm.getByRole('button', { name: 'Keep' }).click();
  await expect(list(page).getByRole('button', { name: /Price validity/ })).toBeVisible();
  await editor(page).getByRole('button', { name: 'Delete' }).click();
  await confirm.getByRole('button', { name: 'Delete' }).click();
  await expect(list(page).getByRole('button', { name: /Price validity/ })).toHaveCount(0);
  await expect(editor(page).getByRole('textbox', { name: 'Name' })).toHaveValue('Travel');
  await expect(page.getByText('1 rule · 1 on')).toBeVisible();
});

test('the header lists the approvers in use under "Acting as" and keeps the choice after a reload', async ({ page, request }) => {
  await addRule(request, { name: 'Price validity', words: 'Prices are valid for 90 days.', approver: 'VP of Sales' });
  await addRule(request, { name: 'Payment', words: 'Payment within 45 days.', approver: 'VP of Sales' });
  await addRule(request, { name: 'Liability', words: 'Liability is capped.', approver: 'Legal Director' });
  await page.goto('/');
  const acting = page.getByRole('button', { name: /Acting as/ });
  await expect(acting).toContainText('No role');
  await acting.click();
  await expect(page.getByRole('option')).toHaveText(['No role', 'VP of Sales', 'Legal Director']);
  await page.getByRole('option', { name: 'Legal Director' }).click();
  await expect(acting).toContainText('Legal Director');
  await page.reload();
  await expect(page.getByRole('button', { name: /Acting as/ })).toContainText('Legal Director');
  await page.goto('/bids/durham/facts');
  await expect(page.getByRole('button', { name: /Acting as/ })).toContainText('Legal Director');
  await page.getByRole('button', { name: /Acting as/ }).click();
  await page.getByRole('option', { name: 'No role' }).click();
  await expect(page.getByRole('button', { name: /Acting as/ })).toContainText('No role');
});
