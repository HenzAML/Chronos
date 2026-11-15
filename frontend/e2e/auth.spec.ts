import { expect, test } from '@playwright/test'
import { authHeaders, seed, signIn, signInAsCoordinator } from './env.ts'

test('sign-up: a new instructor gets the instructor screens only', async ({ page }) => {
  seed('--tight')
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()

  await page.getByRole('button', { name: 'New instructor? Create an account' }).click()
  await page.getByLabel('Full name').fill('Dr. Nida Signup')
  await page.getByLabel('Email').fill('nida@e2e.test')
  await page.getByLabel('Phone number').fill('081 111 2222')
  await page.getByLabel('Password').fill('secret-e2e')
  await page.getByRole('button', { name: 'Create account' }).click()

  await expect(page.locator('.whoami')).toContainText('Dr. Nida Signup')
  await expect(page.locator('.whoami')).toContainText('Instructor')
  await expect(page.getByRole('heading', { name: 'My courses' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Timetable' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Dashboard' })).toHaveCount(0)
  // A coordinator address typed by hand does not open the coordinator screen.
  await page.goto('/rooms')
  await expect(page.getByText('Page not found.')).toBeVisible()

  await page.getByRole('link', { name: 'Profile' }).click()
  await expect(page.getByLabel('Phone number')).toHaveValue('081 111 2222')
  await page.getByLabel('Full name').fill('Dr. Nida S.')
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.locator('.whoami')).toContainText('Dr. Nida S.')

  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
})

test('sign-in: a wrong password is refused with a message', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('Email').fill('nobody@e2e.test')
  await page.getByLabel('Password').fill('wrong-password')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.locator('.alert-error')).toContainText('Invalid login credentials')
})

test('users: a coordinator confirms a claimed record, then promotes the account', async ({ page, browser }) => {
  seed('--tight')
  await signInAsCoordinator(page)
  const res = await page.request.post('/api/instructors', {
    headers: await authHeaders(page),
    data: { name: 'Dr. Existing Record', email: 'existing@e2e.test' },
  })
  expect(res.ok()).toBe(true)

  // Someone signs up with that record's email: they wait.
  const other = await (await browser.newContext()).newPage()
  await other.goto('/')
  await other.getByRole('button', { name: 'New instructor? Create an account' }).click()
  await other.getByLabel('Full name').fill('Existing Person')
  await other.getByLabel('Email').fill('existing@e2e.test')
  await other.getByLabel('Phone number').fill('081 333 4444')
  await other.getByLabel('Password').fill('secret-e2e')
  await other.getByRole('button', { name: 'Create account' }).click()
  await expect(other.getByRole('heading', { name: 'Waiting for a coordinator' })).toBeVisible()
  await expect(other.getByText('Dr. Existing Record')).toBeVisible()

  await page.getByRole('link', { name: 'Users' }).click()
  await expect(page.getByText('1 account waiting for you')).toBeVisible()
  await page.getByRole('button', { name: 'Yes, link to Dr. Existing Record' }).click()
  const row = page.getByRole('row').filter({ hasText: 'existing@e2e.test' })
  await expect(row).toContainText('Dr. Existing Record')
  await expect(page.getByText('waiting for you')).toHaveCount(0)

  await other.getByRole('button', { name: 'Check again' }).click()
  await expect(other.locator('.whoami')).toContainText('Instructor')

  await row.getByRole('button', { name: 'Make coordinator' }).click()
  await expect(row.getByRole('button', { name: 'Make instructor' })).toBeVisible()
  await other.reload()
  await expect(other.getByRole('link', { name: 'Dashboard' })).toBeVisible()
  await expect(other.locator('.whoami')).toContainText('Academic coordinator')
})

test('signed out: the API refuses requests without a session', async ({ page }) => {
  expect((await page.request.get('/api/courses')).status()).toBe(401)
  await signIn(page, 'plain@e2e.test')
  expect((await page.request.get('/api/rooms', { headers: await authHeaders(page) })).status())
    .toBe(403)
})
