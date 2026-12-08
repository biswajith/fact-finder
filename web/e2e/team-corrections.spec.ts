import { type Page, expect, test } from '@playwright/test';

// A document read after the bid team changed a value (DECISIONS 7.5). The bid `tidewater` is Harbor's three documents, each
// added when it was read, with two team changes between them (web/e2e/server.py, TEAM_CHANGES): the proposals due date, set
// the day Addendum 1 was issued, is under review against it; the demonstrations date, set four days before the addendum was
// issued, the addendum's later issue applied by itself. The test makes the bid anew each time, so nothing it chose is left.

const TITLE = 'Addendum 1 gives proposal due as 2027-03-19 14:00 PT; the bid team set 2027-03-15 14:00 PT';

async function choose(page: Page, option: string): Promise<void> {
  const conflict = page.getByRole('article', { name: TITLE });
  await conflict.getByRole('listitem').filter({ hasText: option }).getByRole('button', { name: 'Choose' }).click();
  await expect(conflict).toContainText(`Resolved: ${option}.`);
}

test('a team value under review: keep ours, reopen, then use the document, and the Changes page shows both documents\' choices', async ({ page, request }) => {
  expect((await request.post('/api/test/team-bid')).ok(), 'making the bid tidewater anew').toBeTruthy();

  // The value stays the team's, marked under review, and leads to its conflict.
  await page.goto('/bids/tidewater/values');
  const due = page.getByRole('row', { name: 'Proposal: Due' });
  await expect(due).toContainText('2027-03-15 14:00 PT');
  await due.getByRole('link', { name: 'Under review: open its conflict' }).click();

  const conflict = page.getByRole('article', { name: TITLE });
  await expect(conflict).toContainText('Team correction');
  await expect(conflict).toContainText('You made the change on 2027-02-24 (The buyer moved it on the phone)');
  await expect(conflict.getByRole('listitem').filter({ hasText: 'Use the document' })).toContainText('2027-03-19 14:00 PT');
  await expect(conflict.getByRole('listitem').filter({ hasText: 'Keep ours' })).toContainText('2027-03-15 14:00 PT');
  await expect(conflict.getByRole('listitem').filter({ hasText: 'Ask the buyer' }).getByRole('button', { name: 'Ask' })).toBeVisible();

  // Keep ours: the team's value stands, set by the team, no longer under review.
  await choose(page, 'Keep ours');
  await page.goto('/bids/tidewater/values');
  await expect(due).toContainText('Set by you');
  await expect(due.getByRole('link', { name: 'Under review: open its conflict' })).toHaveCount(0);

  // Reopen, then use the document: the addendum's value holds, and the team's is in the history.
  await page.goto('/bids/tidewater/conflicts?status=all');
  await conflict.getByRole('button', { name: 'Reopen' }).click();
  await expect(conflict.getByRole('listitem').filter({ hasText: 'Keep ours' }).getByRole('button', { name: 'Choose' })).toBeVisible();
  await choose(page, 'Use the document');

  await page.goto('/bids/tidewater/values');
  await expect(due).toContainText('2027-03-19 14:00 PT');
  const earlier = due.getByRole('list', { name: 'Earlier values' }).getByRole('listitem').filter({ hasText: '2027-03-15 14:00 PT' });
  await expect(earlier).toContainText('Set by you on 24 Feb 2027');
  await expect(earlier).toContainText('The buyer moved it on the phone');
  await expect(earlier).toContainText('Retired by Addendum 1');

  // The Changes page: the choice retired the team's value; the addendum applied itself on the other date; its row lists both.
  await page.goto('/bids/tidewater/changes');
  const used = page.getByRole('listitem', { name: /^Resolved a conflict/ }).filter({ hasText: 'Chosen: Use the document' });
  await expect(used.getByRole('region', { name: 'What it changed' })).toContainText("Retired the bid team's value of proposal.due: it follows the documents again");
  const applied = page.getByRole('listitem', { name: "Addendum 1 applied (issued after the bid team's change)" });
  await expect(applied.getByRole('region', { name: 'What it changed' })).toContainText("Retired the bid team's value of demonstrations.date");
  await expect(applied).toContainText("Why: Issued after the bid team's change");

  const met = page.getByRole('listitem', { name: 'Read Addendum 1' }).getByRole('region', { name: 'Your changes it met' });
  await expect(met.getByRole('listitem').filter({ hasText: 'proposal due' })).toContainText("The documents' value applies");
  await expect(met.getByRole('listitem').filter({ hasText: 'demonstrations date' })).toContainText("The documents' value applies");
});

test('setting a value under review again keeps the team\'s value and closes its conflict as Keep ours, with the reason given', async ({ page, request }) => {
  expect((await request.post('/api/test/team-bid')).ok(), 'making the bid tidewater anew').toBeTruthy();

  await page.goto('/bids/tidewater/values');
  const due = page.getByRole('row', { name: 'Proposal: Due' });
  await expect(due.getByRole('link', { name: 'Under review: open its conflict' })).toBeVisible();
  await due.getByRole('button', { name: 'Set value of Proposal: Due' }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toContainText('This value is under review. Setting it again as it is keeps it: its conflict closes as Keep ours');
  await expect(dialog.getByRole('textbox', { name: 'Value' })).toHaveValue('2027-03-15 14:00 PT');
  await dialog.getByRole('textbox', { name: 'Why (optional)' }).fill('Checked with the buyer again');
  await dialog.getByRole('button', { name: 'Set value' }).click();

  // The value is the team's, decided, and no longer under review.
  await expect(due.getByText('Set by you')).toBeVisible();
  await expect(due).toContainText('2027-03-15 14:00 PT');
  await expect(due.getByRole('link', { name: 'Under review: open its conflict' })).toHaveCount(0);

  // Its conflict is resolved as Keep ours, and the Changes page lists that choice with the reason typed.
  await page.goto('/bids/tidewater/conflicts?status=all');
  await expect(page.getByRole('article', { name: TITLE })).toContainText('Resolved: Keep ours.');
  await page.goto('/bids/tidewater/changes');
  const kept = page.getByRole('listitem', { name: /^Resolved a conflict/ }).filter({ hasText: 'Chosen: Keep ours' });
  await expect(kept).toContainText(TITLE);
  await expect(kept).toContainText('Why: Checked with the buyer again');
});
