import { execFileSync } from 'node:child_process'
import path from 'node:path'
import { expect, type Page } from '@playwright/test'

export const API_PORT = 5002
export const WEB_PORT = 5174
export const AUTH_PORT = 5003       // e2e/fake-auth.mjs stands in for Supabase Auth
export const AUTH_URL = `http://localhost:${AUTH_PORT}`
export const AUTH_SECRET = 'e2e-secret-long-enough-for-hs256-0123456789'
export const DB_URL = process.env.E2E_DATABASE_URL
  ?? 'postgresql://chronos:chronos@localhost:5432/chronos_e2e'

export const BACKEND = path.resolve(import.meta.dirname, '..', '..', 'backend')
export const PY = path.join(BACKEND, '.venv',
  process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python')

export function py(...args: string[]) {
  execFileSync(PY, args, {
    cwd: BACKEND, stdio: 'pipe', env: { ...process.env, DATABASE_URL: DB_URL },
  })
}

/** Wipe the e2e database (accounts too) and load one seed profile. */
export const seed = (...flags: string[]) => py('scripts/seed.py', '--reset', ...flags)

const PASSWORD = 'secret-e2e'

/** Sign in through the sign-in page. The account is created first if needed. */
export async function signIn(page: Page, email: string, name = email.split('@')[0]) {
  await fetch(`${AUTH_URL}/auth/v1/signup`, {      // "already registered" is fine
    method: 'POST',
    body: JSON.stringify({ email, password: PASSWORD, data: { name, phone: '02 470 8000' } }),
  })
  await page.goto('/')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('button', { name: 'Sign out' }).first()).toBeVisible()
}

/** Call after seed(): the seed wipes accounts. */
export async function signInAsCoordinator(page: Page) {
  await signIn(page, 'coordinator@e2e.test', 'Coordinator')
  py('scripts/make_coordinator.py', 'coordinator@e2e.test')
  await page.reload()
  await expect(page.getByRole('link', { name: 'Dashboard' })).toBeVisible()
}

/** Headers for page.request calls to /api as the signed-in account. */
export async function authHeaders(page: Page) {
  const token = await page.evaluate(
    () => JSON.parse(localStorage.getItem('chronos-auth')!).access_token as string)
  return { Authorization: `Bearer ${token}` }
}
