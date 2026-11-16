import { defineConfig } from '@playwright/test'
import {
  API_PORT, AUTH_PORT, AUTH_SECRET, AUTH_URL, DB_URL, PY, WEB_PORT,
} from './e2e/env.ts'

// Own database, own ports: the dev servers and dev data are never touched.
export default defineConfig({
  testDir: 'e2e',
  globalSetup: './e2e/global-setup.ts',
  workers: 1,               // the tests share one database
  timeout: 120_000,         // a solve may take up to 30s
  expect: { timeout: 60_000 },
  reporter: [['list']],
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    trace: 'retain-on-failure',
    // E2E_BROWSER=msedge or chrome uses the installed browser, for machines
    // where Windows blocks Playwright's own unsigned download.
    channel: process.env.E2E_BROWSER,
  },
  webServer: [
    {
      command: `node e2e/fake-auth.mjs ${AUTH_PORT} ${AUTH_SECRET}`,
      port: AUTH_PORT,
      reuseExistingServer: false,
    },
    {
      command: `"${PY}" -m flask --app wsgi run --port ${API_PORT}`,
      cwd: '../backend',
      // No AI in tests: an empty key wins over the one in .env.
      env: { DATABASE_URL: DB_URL, SUPABASE_JWT_SECRET: AUTH_SECRET, OPENROUTER_API_KEY: '' },
      port: API_PORT,       // not a url: the database is created after the servers start
      reuseExistingServer: false,
    },
    {
      command: `npx vite --port ${WEB_PORT} --strictPort`,
      env: {
        API_TARGET: `http://127.0.0.1:${API_PORT}`,
        VITE_SUPABASE_URL: AUTH_URL, VITE_SUPABASE_KEY: 'e2e',
      },
      url: `http://localhost:${WEB_PORT}`,
      reuseExistingServer: false,
    },
  ],
})
