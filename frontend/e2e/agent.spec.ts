import { expect, test } from '@playwright/test'
import { seed, signInAsCoordinator } from './env.ts'

// The language model is scripted (e2e/fake-auth.mjs). Everything else is real:
// the solver runs, the plan, the trial timetable and the applied changes.
test('Fix with AI: plan, instruction, trial timetable, then apply', async ({ page }) => {
  test.setTimeout(300_000)
  seed('--conflict')        // DEMO904: Dr. Demo Gaps never has two hours in a row
  await signInAsCoordinator(page)
  await page.getByRole('button', { name: 'Generate schedule' }).click()
  const result = page.locator('.alert').filter({ hasText: /Schedule #\d+/ })
  await expect(result).toContainText('7 of 93 classes left out')

  await result.getByRole('button', { name: 'Fix with AI' }).click()
  const plan = page.locator('.agent-plan')
  await expect(plan).toContainText('Now: 86 of 93 classes placed.')
  // The script asked for Dr. Demo Gaps's whole week; the plan asks for what is used.
  const change = plan.getByRole('checkbox')
  await expect(change).toHaveCount(1)
  await expect(plan.locator('.agent-changes label')).toHaveText(
    /^Make Dr\. Demo Gaps also available \w{3} \d\d:00-\d\d:00$/)
  await expect(plan).toContainText('With every change below: 87 of 93.')

  // An instruction asks for a new plan and reaches the model.
  await page.getByLabel('Not right? Tell the assistant what to change').fill('Keep Fridays free')
  await page.getByRole('button', { name: 'New plan' }).click()
  await expect(plan).toContainText('Instructions: Keep Fridays free')

  // Nothing is applied before the trial is shown.
  await expect(page.getByRole('button', { name: /Apply/ })).toHaveCount(0)
  await page.getByRole('button', { name: 'Show trial timetable' }).click()
  await expect(page.getByRole('status', { name: 'Trial result' }))
    .toContainText('Trial timetable: 87 of 93 classes placed.')

  await page.getByRole('button', { name: 'Apply 1 change(s) and generate' }).click()
  await expect(page).toHaveURL(/\/timetable$/)
  const left = page.locator('.unscheduled > li')
  await expect(left).toHaveCount(6)
  await expect(left.filter({ hasText: 'DEMO904' })).toHaveCount(0)

  // The change is in the data now, and the trial timetable is gone.
  await page.goto('/instructors')
  await expect(page.getByRole('row').filter({ hasText: 'Dr. Demo Gaps' }).getByRole('cell').nth(2))
    .not.toHaveText('4')
})
