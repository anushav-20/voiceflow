import { test } from '@playwright/test';
import path from 'node:path';

// `npm run e2e:screenshots` regenerates the images used in the README.
test.skip(!process.env.SCREENSHOTS, 'screenshots only on demand');
const out = (n: string) => path.join(__dirname, '..', '..', 'docs', 'screenshots', `${n}.png`);

test('capture README screenshots', async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  await page.goto('/');
  await page.screenshot({ path: out('home') });

  await page.goto('/register');
  await page.getByLabel('Name').fill('Priya Sharma');
  await page.getByLabel('Email').fill(`shots-${Date.now()}@example.com`);
  await page.getByLabel('Password').fill('correct-horse-battery');
  await page.getByRole('button', { name: 'Create account' }).click();
  await page.getByRole('link', { name: 'New agent' }).click();
  await page.getByLabel('Name', { exact: true }).fill('Support Concierge');
  await page.getByLabel('Description').fill('Answers product and billing questions for Acme.');
  await page.getByLabel('System prompt').fill('You are the Acme support concierge. Be warm, concise and accurate. Offer to escalate billing disputes.');
  await page.getByLabel('First message').fill('Hi, this is Acme support. How can I help?');
  await page.getByRole('button', { name: 'Create agent' }).click();
  await page.getByRole('button', { name: 'Deploy' }).click();
  await page.getByRole('button', { name: 'Start call' }).click();
  const say = async (t: string) => { await page.getByLabel('Message to agent').fill(t); await page.getByRole('button', { name: 'Send' }).click(); await page.waitForTimeout(700); };
  await page.waitForTimeout(800);
  await say('Hi, I was double charged on my last invoice.');
  await say('Can you check what plan I am on?');
  await say('Great, thanks for the help!');
  await page.screenshot({ path: out('agent-call'), fullPage: true });
  await page.getByRole('button', { name: 'End call' }).click();
  await page.waitForTimeout(500);

  for (const [route, name] of [['/dashboard', 'dashboard'], ['/conversations', 'conversations'], ['/analytics', 'analytics'], ['/billing', 'billing']] as const) {
    await page.goto(route);
    await page.waitForTimeout(600);
    await page.screenshot({ path: out(name), fullPage: true });
  }
  await page.getByRole('link', { name: 'Conversations' }).click();
  await page.getByRole('link', { name: /20\d\d/ }).first().click();
  await page.waitForTimeout(500);
  await page.screenshot({ path: out('transcript'), fullPage: true });

  const admin = await browser.newContext({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1 });
  const ap = await admin.newPage();
  await ap.goto('/login');
  await ap.getByLabel('Email').fill('admin@example.com');
  await ap.getByLabel('Password').fill('admin-password-123');
  await ap.getByRole('button', { name: 'Sign in' }).click();
  await ap.getByRole('link', { name: 'Admin' }).click();
  await ap.waitForTimeout(800);
  await ap.screenshot({ path: out('admin'), fullPage: true });
});
