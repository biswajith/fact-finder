import { type APIRequestContext, type Page, expect, test } from '@playwright/test';

// A document read after the bid team changed a value (DECISIONS 7.5; the owner's rule of 2026-12-09: the last discovered fact
// wins, by upload date). The bid `tidewater` is Harbor's three documents, each added when it was read, with two team changes
// before Addendum 1 was uploaded (web/e2e/server.py, TEAM_CHANGES): the addendum applies by itself on both. `reopened` takes
// back its choice on the proposals due date, as the Changes page offers, which leaves the team's value under review against
// it. The test makes the bid anew each time, so nothing it chose is left.

const TITLE = 'Addendum 1 gives proposal due as 2027-03-19 14:00 PT; the bid team set 2027-03-15 14:00 PT';

async function choose(page: Page, option: string): Promise<void> {
  const conflict = page.getByRole('article', { name: TITLE });
  await conflict.getByRole('button', { name: option, exact: true }).click();
  await expect(conflict).toContainText(`Resolved: ${option}.`);
}

/** Makes the bid anew and takes back the addendum's own choice on the proposals due date (Undo on the Changes page). */
async function reopened(page: Page, request: APIRequestContext): Promise<void> {
  expect((await request.post('/api/test/team-bid')).ok(), 'making the bid tidewater anew').toBeTruthy();
  await page.goto('/bids/tidewater/values');
  await expect(page.getByRole('row', { name: 'Proposal: Due' })).toContainText('2027-03-19 14:00 PT');
  await page.goto('/bids/tidewater/changes');
  const applied = page.getByRole('listitem', { name: "Addendum 1 applied (uploaded after the bid team's change)" }).filter({ hasText: TITLE });
  await applied.getByRole('button', { name: /^Undo change/ }).click();
  await expect(applied).toContainText('Undone');
}

test('a team value under review: keep ours, reopen, then use the document, and the Changes page shows both documents\' choices', async ({ page, request }) => {
  await reopened(page, request);

  // The value is the team's again, marked under review the team's, marked under review, and leads to its conflict.
  await page.goto('/bids/tidewater/values');
  const due = page.getByRole('row', { name: 'Proposal: Due' });
  await expect(due).toContainText('2027-03-15 14:00 PT');
  await due.getByRole('link', { name: 'Under review: open its conflict' }).click();

  const conflict = page.getByRole('article', { name: TITLE });
  await expect(conflict).toContainText('Team correction');
  await expect(conflict).toContainText('You made the change on 2027-02-24 (The buyer moved it on the phone)');
  const says = (option: string) => conflict.getByRole('group').locator('div').filter({ has: page.getByRole('term').filter({ hasText: option }) }).getByRole('definition');
  await expect(says('Use the document')).toHaveText('2027-03-19 14:00 PT');
  await expect(says('Keep ours')).toHaveText('2027-03-15 14:00 PT');
  await expect(conflict.getByRole('button', { name: 'Ask the buyer' })).toBeVisible();

  // Keep ours: the team's value stands, set by the team, no longer under review.
  await choose(page, 'Keep ours');
  await page.goto('/bids/tidewater/values');
  await expect(due).toContainText('Set by you');
  await expect(due.getByRole('link', { name: 'Under review: open its conflict' })).toHaveCount(0);

  // Reopen, then use the document: the addendum's value holds, and the team's is in the history.
  await page.goto('/bids/tidewater/conflicts?status=all');
  await page.getByRole('navigation', { name: 'Conflicts' }).getByRole('button', { name: TITLE }).click();
  await conflict.getByRole('button', { name: 'Reopen' }).click();
  await expect(conflict.getByRole('button', { name: 'Keep ours' })).toBeVisible();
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
  const applied = page.getByRole('listitem', { name: "Addendum 1 applied (uploaded after the bid team's change)" }).filter({ hasText: 'demonstrations' });
  await expect(applied.getByRole('region', { name: 'What it changed' })).toContainText("Retired the bid team's value of demonstrations.date");
  await expect(applied).toContainText("Why: Uploaded after the bid team's change");

  const met = page.getByRole('listitem', { name: 'Read Addendum 1' }).getByRole('region', { name: 'Your changes it met' });
  await expect(met.getByRole('listitem').filter({ hasText: 'proposal due' })).toContainText("The documents' value applies");
  await expect(met.getByRole('listitem').filter({ hasText: 'demonstrations date' })).toContainText("The documents' value applies");
});

test('setting a value under review again keeps the team\'s value and closes its conflict as Keep ours, with the reason given', async ({ page, request }) => {
  await reopened(page, request);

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
  await page.getByRole('navigation', { name: 'Conflicts' }).getByRole('button', { name: TITLE }).click();
  await expect(page.getByRole('article', { name: TITLE })).toContainText('Resolved: Keep ours.');
  await page.goto('/bids/tidewater/changes');
  const kept = page.getByRole('listitem', { name: /^Resolved a conflict/ }).filter({ hasText: 'Chosen: Keep ours' });
  await expect(kept).toContainText(TITLE);
  await expect(kept).toContainText('Why: Checked with the buyer again');
});
