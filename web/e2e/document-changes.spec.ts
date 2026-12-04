import { expect, test } from '@playwright/test';

// What a document did (docs/document-changes-plan.md): the Changes page shows an item for each document that was read, and
// a conflict says who said each fact. Both are read from Harbor, a made-up bid with an RFP, Addendum No. 1 and a call.
// Nothing here changes Harbor.

test('the item for an addendum shows each date it moved, what it gave no value for, and links to the new fact', async ({ page }) => {
  await page.goto('/bids/harbor/changes');
  const item = page.getByRole('listitem', { name: 'Read Addendum 1' });

  const due = item.getByRole('paragraph').filter({ hasText: 'Proposal due' });
  await expect(due.getByRole('deletion')).toHaveText('2027-03-12 14:00 PT');
  await expect(due.getByRole('insertion')).toHaveText('2027-03-19 14:00 PT');

  const questions = item.getByRole('paragraph').filter({ hasText: 'Questions due' });
  await expect(questions.getByRole('deletion')).toHaveText('2027-02-19 16:00 PT');
  await expect(questions).toContainText('No new value given');

  await expect(item.getByRole('button', { name: /^Undo/ })).toHaveCount(0);
  await expect(item).toContainText('To undo one of these, reject the link on the fact.');

  await due.getByRole('link', { name: 'Open the fact' }).click();
  await expect(page).toHaveURL(/\/bids\/harbor\/facts\?.*fact=f_6146064489/);
  await expect(page.getByRole('article', { name: 'Fact' })).toContainText('2027-03-19');
});

test('a conflict says the buyer said the call\'s fact, and says nothing of the RFP\'s', async ({ page }) => {
  await page.goto('/bids/harbor/conflicts');
  const conflict = page.getByRole('article', { name: /initial contract term/i });

  const call = conflict.getByRole('listitem').filter({ has: page.getByRole('link', { name: /two years/ }) });
  await expect(call).toContainText(/The buyer said this on Call 2 Mar \(Priya Raman\)/);
  const rfp = conflict.getByRole('listitem').filter({ has: page.getByRole('link', { name: /three years/ }) });
  await expect(rfp).toBeVisible();
  await expect(rfp).not.toContainText('said this');
});
