import { expect, test } from '@playwright/test';
import { resetChat } from './helpers';

// Changing a tab or a filter on a page changes one query parameter; the open assistant (chat=1) and what is typed in it stay.

test.beforeEach(async ({ request }) => {
  await resetChat(request, 'durham');
});

test('switching a tab of the developer page keeps the assistant open with its unsent message', async ({ page }) => {
  await page.goto('/bids/durham/dev');
  await page.getByRole('button', { name: 'Assistant' }).click();
  const chat = page.getByRole('complementary', { name: 'Chat' });
  await chat.getByRole('textbox', { name: 'Message' }).fill('A question I have not sent yet');
  await page.getByRole('tab', { name: 'Costs' }).click();
  await expect(page).toHaveURL(/tab=costs/);
  await expect(page).toHaveURL(/chat=1/);
  await expect(chat.getByRole('textbox', { name: 'Message' })).toHaveValue('A question I have not sent yet');
});

test('picking which facts the overview shows keeps the assistant open', async ({ page }) => {
  await page.goto('/bids/durham/overview');
  await page.getByRole('button', { name: 'Assistant' }).click();
  const chat = page.getByRole('complementary', { name: 'Chat' });
  await expect(chat).toBeVisible();
  await page.getByRole('button', { name: /Which facts/ }).click();
  await page.getByRole('option', { name: 'Bid facts' }).click();
  await expect(page).toHaveURL(/view=Bid/);
  await expect(page).toHaveURL(/chat=1/);
  await expect(page.getByRole('link', { name: /Risks/ })).toHaveAttribute('href', /flag=risk&view=Bid/);
  await expect(chat).toBeVisible();
});

test('picking what the values page shows keeps the assistant open', async ({ page }) => {
  await page.goto('/bids/durham/values');
  await page.getByRole('button', { name: 'Assistant' }).click();
  const chat = page.getByRole('complementary', { name: 'Chat' });
  await expect(chat).toBeVisible();
  await page.getByRole('button', { name: /Show/ }).click();
  await page.getByRole('option', { name: 'With other stated values' }).click();
  await expect(page).toHaveURL(/show=/);
  await expect(page).toHaveURL(/chat=1/);
  await expect(chat).toBeVisible();
});

test('moving to another page of the bid keeps the assistant open', async ({ page }) => {
  await page.goto('/bids/durham/overview');
  await page.getByRole('button', { name: 'Assistant' }).click();
  const chat = page.getByRole('complementary', { name: 'Chat' });
  await chat.getByRole('textbox', { name: 'Message' }).fill('A question I have not sent yet');
  const nav = page.getByRole('navigation', { name: 'This bid' });
  await nav.getByRole('link', { name: /Conflicts/ }).click();
  await expect(page).toHaveURL(/\/bids\/durham\/conflicts\?.*chat=1/);
  await expect(chat).toBeVisible();
  await expect(chat.getByRole('textbox', { name: 'Message' })).toHaveValue('A question I have not sent yet');
  await nav.getByRole('link', { name: /Facts/ }).click();
  await expect(page).toHaveURL(/\/bids\/durham\/facts\?.*chat=1/);
  await expect(chat).toBeVisible();
  await expect(chat.getByRole('textbox', { name: 'Message' })).toHaveValue('A question I have not sent yet');
});

test('the unsent message follows the user to Facts and on to another page', async ({ page }) => {
  await page.goto('/bids/durham/overview');
  await page.getByRole('button', { name: 'Assistant' }).click();
  const chat = page.getByRole('complementary', { name: 'Chat' });
  await chat.getByRole('textbox', { name: 'Message' }).fill('Typed on the overview');
  const nav = page.getByRole('navigation', { name: 'This bid' });
  await nav.getByRole('link', { name: /Facts/ }).click();
  await expect(page).toHaveURL(/\/bids\/durham\/facts\?.*chat=1/);
  await expect(chat.getByRole('textbox', { name: 'Message' })).toHaveValue('Typed on the overview');
  await nav.getByRole('link', { name: /Conflicts/ }).click();
  await expect(page).toHaveURL(/\/bids\/durham\/conflicts\?.*chat=1/);
  await expect(chat.getByRole('textbox', { name: 'Message' })).toHaveValue('Typed on the overview');
});

test('the unsent message is still in the box when the assistant is hidden and opened again', async ({ page }) => {
  await page.goto('/bids/durham/overview');
  await page.getByRole('button', { name: 'Assistant' }).click();
  const chat = page.getByRole('complementary', { name: 'Chat' });
  await chat.getByRole('textbox', { name: 'Message' }).fill('Typed before hiding');
  await page.getByRole('button', { name: 'Hide assistant' }).click();
  await expect(chat).toHaveCount(0);
  await page.getByRole('button', { name: 'Assistant' }).click();
  await expect(chat.getByRole('textbox', { name: 'Message' })).toHaveValue('Typed before hiding');
});

test('closing the assistant keeps it closed on the next page', async ({ page }) => {
  await page.goto('/bids/durham/overview');
  await page.getByRole('button', { name: 'Assistant' }).click();
  const chat = page.getByRole('complementary', { name: 'Chat' });
  await expect(chat).toBeVisible();
  await page.getByRole('button', { name: 'Hide assistant' }).click();
  await expect(chat).toHaveCount(0);
  await page.getByRole('navigation', { name: 'This bid' }).getByRole('link', { name: /Conflicts/ }).click();
  await expect(page).toHaveURL(/\/bids\/durham\/conflicts/);
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  await expect(page).not.toHaveURL(/chat=1/);
  await expect(chat).toHaveCount(0);
});
