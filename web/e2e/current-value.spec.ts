import { expect, test } from '@playwright/test';
import { askChat, resetChat, undoValue } from './helpers';

// A keyed value that changes (DECISIONS 8.3): the fact stays as a record of what its source said, and shows the value that
// holds now, in its row and in its panel. Before, only the Values page showed it, and no test looked at the fact.

test('when the chat sets a value, the fact its answer cites shows the new value, in its panel and in its row', async ({ page, request }) => {
  await resetChat(request, 'durham');
  const chat = await askChat(page, 'Total employees is now 3,050');

  // the answer cites the fact that states the total (its ID is fixed in the test bid): open it from there
  await chat.getByRole('link', { name: 'Open fact f_310b74ddf6' }).click();

  const now = page.getByRole('article', { name: 'Fact' }).getByRole('note', { name: 'Current value' });
  await expect(now).toContainText('Now 3,050 employees');
  await expect(now).toContainText('Set by you');
  await expect(now).toContainText('This fact records 2,903 employees, as its source says');
  await expect(now.getByRole('link', { name: 'See it on the Values page' })).toHaveAttribute('href', '/bids/durham/values?q=total-employees.count');

  await page.goto('/bids/durham/facts?q=Total%20employees');
  const row = page.getByRole('link', { name: /Total employees: 2,903\./ });
  await expect(row).toContainText('Now 3,050 employees');

  await resetChat(request, 'durham'); // undo the chat's change: Durham is left as it was
  await page.reload();
  await expect(row).toBeVisible();
  await expect(row).not.toContainText('Now 3,050 employees');
});

test('a value set by hand on the Values page shows on the fact that states the old one, and its link leads back', async ({ page, request }) => {
  await undoValue(request, 'durham', 'employee.count'); // a run that stopped halfway may have left it set
  await page.goto('/bids/durham/values');
  await page.getByRole('searchbox', { name: 'Search the values' }).fill('employee.count');
  const value = page.getByRole('row', { name: 'Employee: Count' });
  await value.getByRole('button', { name: /Set value of/ }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('textbox', { name: 'Value' }).fill('2,950 employees');
  await dialog.getByRole('textbox', { name: /Why/ }).fill('Confirmed by HR');
  await dialog.getByRole('button', { name: 'Set value' }).click();
  await expect(value).toContainText('Set by you');

  await page.goto('/bids/durham/facts?q=about%202%2C900%20employees');
  const row = page.getByRole('link', { name: /The City has about 2,900 employees/ });
  await expect(row).toContainText('Now 2,950 employees');
  await row.click();
  const now = page.getByRole('article', { name: 'Fact' }).getByRole('note', { name: 'Current value' });
  await expect(now).toContainText('This fact records 2,900 employees, as its source says');
  await now.getByRole('link', { name: 'See it on the Values page' }).click();
  await expect(page.getByRole('searchbox', { name: 'Search the values' })).toHaveValue('employee.count');
  await expect(page.getByRole('row', { name: 'Employee: Count' })).toContainText('2,950 employees');

  await undoValue(request, 'durham', 'employee.count'); // Durham is left as it was
});
