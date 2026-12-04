import { expect, test } from '@playwright/test';
import { askChat, resetChat } from './helpers';

// What the chat tells the customer about its own work: the plan's changes in the tray, "What changed" under a reply, and a work
// line that says when not every step was done. The scripted chat is in server.py (`scripted_chat`).

test.beforeEach(async ({ request }) => {
  await resetChat(request, 'durham');
});

test.afterEach(async ({ request }) => {
  await resetChat(request, 'durham'); // undo the chat's change: Durham is left as it was
});

test('a waiting plan lists the change it holds, and after a yes the reply shows what changed', async ({ page }) => {
  const chat = await askChat(page, 'Write the solicitation number out in full');
  const tray = chat.getByRole('region', { name: 'Plan waiting for your answer' });
  const listed = tray.getByRole('list', { name: 'It would change' });
  await expect(listed.getByRole('listitem')).toHaveCount(1);
  await expect(listed.getByRole('listitem')).toContainText('Edit');
  await expect(listed.getByRole('link', { name: /^Open fact f_/ })).toBeVisible();
  await expect(tray.getByText(/It would change \d+ record/)).toHaveCount(0);

  await tray.getByRole('button', { name: 'Yes, proceed' }).click();
  await expect(chat.getByText('Done: the solicitation number is written out in full.')).toBeVisible();
  await expect(tray).toHaveCount(0);

  const report = chat.getByRole('region', { name: 'What changed' });
  const changed = report.getByRole('list', { name: 'Changed', exact: true });
  await expect(changed.getByRole('listitem')).toHaveCount(1);
  await expect(changed.getByRole('listitem')).toContainText('Edited a fact');
  await expect(changed.getByRole('listitem')).toContainText('RFP 24-0031');
  await expect(changed.getByRole('link', { name: /^Open fact f_/ })).toBeVisible();
  await expect(report.getByRole('list', { name: 'Not changed' })).toHaveCount(0);
  // every step was done: the work line keeps its words
  await expect(chat.getByRole('button', { name: /^Worked through 2 steps you approved/ })).toBeVisible();
});

test('a plain answer has no "What changed"', async ({ page }) => {
  const chat = await askChat(page, 'When is go-live?');
  await expect(chat.getByText('The City expects go-live in 2026')).toBeVisible();
  await expect(chat.getByRole('button', { name: /^Worked through 2 steps/ })).toBeVisible();
  await expect(chat.getByRole('region', { name: 'What changed' })).toHaveCount(0);
});

test('a change the plan listed and never made is shown as not changed, and the work line says not every step was done', async ({ page }) => {
  const chat = await askChat(page, 'Change the full-time employee count to 2,500');
  await expect(chat.getByText('I could not change the count.')).toBeVisible();
  const report = chat.getByRole('region', { name: 'What changed' });
  const notChanged = report.getByRole('list', { name: 'Not changed' });
  await expect(notChanged.getByRole('listitem')).toHaveCount(1);
  await expect(notChanged.getByRole('listitem')).toContainText('Full-time employees: 2,459.');
  await expect(notChanged.getByRole('link', { name: /^Open fact f_/ })).toBeVisible();
  await expect(report.getByRole('list', { name: 'Changed', exact: true })).toHaveCount(0);

  const work = chat.getByRole('button', { name: /^Did 1 of 2 steps/ });
  await expect(work).toBeVisible();
  await work.click();
  await expect(chat.getByRole('listitem').filter({ hasText: /^Change .*to say 2,500/ })).toContainText('(not done)');
  await expect(chat.getByRole('listitem').filter({ hasText: /^Answer/ })).not.toContainText('(not done)');
});
