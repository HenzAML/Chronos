import { expect, test } from '@playwright/test'
import { seed, signInAsCoordinator } from './env.ts'

test('a coordinator checks, saves and switches off a rule of their own', async ({ page }) => {
  test.setTimeout(300_000)      // each check solves the timetable twice
  seed('--tight')               // 82 classes, all placed
  await signInAsCoordinator(page)
  await page.goto('/constraints')
  const panel = page.getByRole('region', { name: 'Your rules' })
  await expect(panel).toContainText('No rules yet.')

  // A hard rule that closes the whole week for one course.
  await panel.getByRole('button', { name: 'Add a rule' }).click()
  await page.getByLabel('Name').fill('Course one never')
  await page.getByLabel('Applies to').selectOption('course')
  const picker = page.getByLabel('Add to the rule')
  const course = (await picker.locator('option').nth(1).textContent())!
  const code = course.split(' ')[0]
  await picker.selectOption({ index: 1 })
  for (const day of ['Mon', 'Tue', 'Wed', 'Thu', 'Fri']) {
    await page.locator('table.availability').getByRole('button', { name: day, exact: true }).click()
  }

  const verdict = page.locator('.rule-check')   // the sliders' <output>s are role=status too
  await page.getByRole('button', { name: 'Check this rule' }).click()
  await expect(verdict).toContainText(/\d more class(es)? cannot be placed/)
  await expect(verdict.locator('li').first()).toContainText(code)
  await expect(verdict.locator('li').first()).toContainText('the rule "Course one never"')

  // As a preference nothing is lost, and the page says it cannot be followed.
  await page.getByLabel('Prefer (soft)').check()
  await expect(verdict).toHaveCount(0)      // a changed rule needs a new check
  await page.getByRole('button', { name: 'Check this rule' }).click()
  await expect(verdict).toContainText('All 82 classes are still placed, but the rule would be broken')

  // Saved as a hard rule, the timetable leaves the course out and names the rule.
  await page.getByLabel('Must (hard)').check()
  await page.getByRole('button', { name: 'Save rule' }).click()
  const row = panel.getByRole('row').filter({ hasText: 'Course one never' })
  await expect(row).toContainText('must')
  await expect(row).toContainText(`${code} · 30 time slots`)

  await page.getByRole('link', { name: 'Dashboard' }).click()
  await page.getByRole('button', { name: 'Generate schedule' }).click()
  const result = page.locator('.alert').filter({ hasText: /Schedule #\d+/ })
  const left = result.locator('.unscheduled > li').first()
  await expect(left).toContainText(code)
  await expect(left).toContainText('Ruled out by your rule')
  await result.getByRole('button', { name: 'Find fixes' }).click()
  await expect(left.locator('.fixes > li')).toContainText('Switch off the rule "Course one never"')

  // Switched off, everything fits again.
  await page.getByRole('link', { name: 'Constraints' }).click()
  const saved = page.waitForResponse((r) => r.url().includes('/api/rules/') && r.ok())
  await page.getByLabel('Course one never on').click()     // the box changes once the save is back
  await saved
  await expect(page.getByLabel('Course one never on')).not.toBeChecked()
  await page.getByRole('link', { name: 'Dashboard' }).click()
  await page.getByRole('button', { name: 'Generate schedule' }).click()
  await expect(page.locator('.alert').filter({ hasText: /Schedule #\d+/ }).first())
    .not.toContainText('left out')
})
