import { defineConfig } from '@playwright/test';

// Starts the real stack: FastAPI (SQLite, mock providers) + the production Next.js build.
const chromium = process.env.PW_CHROMIUM_PATH; // optional: use a pre-installed Chromium
export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  fullyParallel: false,
  workers: 1,
  reporter: [['list']],
  use: {
    baseURL: 'http://localhost:3000',
    launchOptions: chromium ? { executablePath: chromium, args: ['--no-sandbox'] } : {},
  },
  webServer: [
    {
      command: 'python -m uvicorn app.main:app --port 8000',
      cwd: '../backend',
      url: 'http://localhost:8000/health',
      reuseExistingServer: !process.env.CI,
      env: { DATABASE_URL: 'sqlite+aiosqlite:////tmp/voiceflow-e2e.db', CELERY_EAGER: 'true', LOCAL_STORAGE_DIR: '/tmp/voiceflow-e2e-data', ADMIN_EMAIL: 'admin@example.com', ADMIN_PASSWORD: 'admin-password-123' },
    },
    { command: 'npm run start', url: 'http://localhost:3000', reuseExistingServer: !process.env.CI },
  ],
});
