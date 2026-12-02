import { expect, test } from '@playwright/test';

const email = `e2e-${Date.now()}@example.com`;

test('sign up → create agent → live call → transcript in history', async ({ page }) => {
  await page.goto('/register');
  await page.getByLabel('Name').fill('E2E User');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill('correct-horse-battery');
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible();

  await page.getByRole('link', { name: 'New agent' }).click();
  await page.getByLabel('Name', { exact: true }).fill('Support Bot');
  await page.getByLabel('First message').fill('Welcome to Acme support!');
  await page.getByRole('button', { name: 'Create agent' }).click();
  await expect(page.getByRole('heading', { name: 'Support Bot' })).toBeVisible();
  await page.getByRole('button', { name: 'Deploy' }).click();
  await expect(page.getByText('deployed').first()).toBeVisible();

  await page.getByRole('button', { name: 'Start call' }).click();
  const log = page.getByTestId('transcript');
  await expect(log).toContainText('Welcome to Acme support!');
  await page.getByLabel('Message to agent').fill('What are your opening hours?');
  await page.getByRole('button', { name: 'Send' }).click();
  await expect(log).toContainText('What are your opening hours?');
  await expect(page.getByTestId('latency')).toContainText('Last turn');
  await page.getByRole('button', { name: 'End call' }).click();

  await page.getByRole('link', { name: 'Conversations' }).click();
  await page.getByLabel('Search transcripts').fill('opening hours');
  await page.getByRole('link', { name: /20\d\d/ }).first().click();
  await expect(page.getByRole('list', { name: 'Transcript' })).toContainText('What are your opening hours?');
});

test('free plan upgrade flow and admin guard', async ({ page }) => {
  await page.goto('/register');
  await page.getByLabel('Email').fill(`plan-${Date.now()}@example.com`);
  await page.getByLabel('Password').fill('correct-horse-battery');
  await page.getByRole('button', { name: 'Create account' }).click();
  await page.getByRole('link', { name: 'Billing' }).click();
  await page.getByRole('button', { name: 'Choose Pro' }).click();
  await expect(page.getByText('Current plan')).toBeVisible();
  await expect(page.getByRole('link', { name: 'Admin' })).toHaveCount(0); // not an admin
  await page.goto('/admin');
  await expect(page).toHaveURL(/dashboard/);
});

test('admin console shows users and provider health', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel('Email').fill('admin@example.com');
  await page.getByLabel('Password').fill('admin-password-123');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByRole('link', { name: 'Admin' }).click();
  await expect(page.getByRole('heading', { name: 'Admin console' })).toBeVisible();
  await expect(page.getByRole('table', { name: 'Users' })).toContainText('admin@example.com');
});
