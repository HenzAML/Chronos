import { expect, test, type Page } from '@playwright/test'
import { seed, signIn, signInAsCoordinator } from './env.ts'

async function addCourse(page: Page, code: string, name: string) {
  await page.getByRole('button', { name: 'Add a course' }).click()
  await page.getByLabel('Code').fill(code)
  await page.getByLabel('Name').fill(name)
}

const card = (page: Page, code: string) => page.getByRole('region', { name: code })

test('instructor: availability, a new course, and preferences for it', async ({ page }) => {
  seed('--tight')
  await signIn(page, 'nida.teacher@e2e.test', 'Dr. Nida')
  await expect(page.getByRole('heading', { name: 'My courses' })).toBeVisible()
  await expect(page.getByText('You teach no courses yet.')).toBeVisible()
  await expect(page.getByText('You have not said when you are available.')).toBeVisible()

  await page.getByRole('link', { name: 'Availability' }).click()
  for (const day of ['Mon', 'Wed']) {
    await page.locator('table.availability').getByRole('button', { name: day, exact: true }).click()
  }
  await expect(page.getByText('12 slot(s) selected.')).toBeVisible()
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByRole('button', { name: 'Saved' })).toBeVisible()

  await page.getByRole('link', { name: 'My courses' }).click()
  await expect(page.getByText('You have not said when you are available.')).toHaveCount(0)
  await addCourse(page, 'ROB700', 'Robotics Studio')
  await page.getByLabel('Expected students').fill('25')
  await page.getByLabel('Projector: essential').check()
  await page.getByRole('button', { name: 'Create course' }).click()

  const robotics = card(page, 'ROB700')
  await expect(robotics).toContainText('Robotics Studio')
  await expect(robotics).toContainText('25 students')
  await expect(robotics).toContainText('Projector *')

  // Each tick is saved on its own; wait for the save before reloading.
  for (const label of ['Mornings (before 12:00)', 'Wed']) {
    const saved = page.waitForResponse((r) => r.url().endsWith('/preferences') && r.ok())
    await robotics.getByLabel(label).check()
    await saved
  }
  await page.reload()
  await expect(card(page, 'ROB700').getByLabel('Mornings (before 12:00)')).toBeChecked()
  await expect(card(page, 'ROB700').getByLabel('Wed')).toBeChecked()
  await expect(card(page, 'ROB700').getByLabel('Mon')).not.toBeChecked()
})

test('duplicates: same code in another spelling is refused, the course is joined instead', async ({ page, browser }) => {
  seed('--tight')
  await signIn(page, 'nida.teacher@e2e.test', 'Dr. Nida')
  await addCourse(page, 'ROB700', 'Robotics Studio')
  await page.getByRole('button', { name: 'Create course' }).click()
  await expect(card(page, 'ROB700')).toBeVisible()

  // Someone else types the same course their own way.
  const other = await (await browser.newContext()).newPage()
  await signIn(other, 'somsak@e2e.test', 'Dr. Somsak')
  await addCourse(other, 'rob-700', 'Robotics')
  const exists = other.locator('.alert-error').filter({ hasText: 'This course already exists' })
  await expect(exists).toContainText('ROB700 — Robotics Studio')
  await expect(exists).toContainText('taught by Dr. Nida')
  await expect(other.getByRole('button', { name: 'Create course' })).toBeDisabled()

  await exists.getByRole('button', { name: 'Join ROB700' }).click()
  await expect(card(other, 'ROB700')).toContainText('Taught with Dr. Nida')
  await page.reload()
  await expect(card(page, 'ROB700')).toContainText('Taught with Dr. Somsak')

  // A similar code is a warning: create only after saying it is another course.
  await addCourse(other, 'RB700', 'Rehabilitation Basics')
  const similar = other.locator('.alert-warn').filter({ hasText: 'A similar course already exists' })
  await expect(similar).toContainText('ROB700 — Robotics Studio')
  await expect(other.getByRole('button', { name: 'Create course' })).toBeDisabled()
  await similar.getByLabel('This is a different course').check()
  await other.getByRole('button', { name: 'Create course' }).click()
  await expect(card(other, 'RB700')).toBeVisible()
  await expect(card(other, 'ROB700')).toBeVisible()

  // Leaving does not delete the course.
  other.once('dialog', (d) => d.accept())
  await card(other, 'ROB700').getByRole('button', { name: 'Leave' }).click()
  await expect(card(other, 'ROB700')).toHaveCount(0)
  await page.reload()
  await expect(card(page, 'ROB700')).toBeVisible()
  await expect(card(page, 'ROB700')).not.toContainText('Taught with')
})

test('coordinator: the duplicate warning, two instructors on a course, instructor sees the timetable', async ({ page, browser }) => {
  seed('--tight')
  const teacher = await (await browser.newContext()).newPage()
  await signIn(teacher, 'nida.teacher@e2e.test', 'Dr. Nida')
  await teacher.getByRole('link', { name: 'Availability' }).click()
  for (const day of ['Mon', 'Tue', 'Wed', 'Thu', 'Fri']) {
    await teacher.locator('table.availability').getByRole('button', { name: day, exact: true }).click()
  }
  await teacher.getByRole('button', { name: 'Save' }).click()
  await expect(teacher.getByRole('button', { name: 'Saved' })).toBeVisible()
  await teacher.getByRole('link', { name: 'My courses' }).click()
  await addCourse(teacher, 'ROB700', 'Robotics Studio')
  await teacher.getByRole('button', { name: 'Create course' }).click()
  await expect(card(teacher, 'ROB700')).toBeVisible()

  await signInAsCoordinator(page)
  await page.getByRole('link', { name: 'Courses' }).click()
  await page.getByRole('button', { name: 'New course' }).click()
  await page.getByLabel('Code').fill('ROB 700')
  await page.getByLabel('Name').fill('Robots')
  await expect(page.locator('.alert-error').filter({ hasText: 'This course already exists' }))
    .toContainText('ROB700 — Robotics Studio')
  await expect(page.getByRole('button', { name: 'Save' })).toBeDisabled()
  await page.getByRole('button', { name: 'Cancel' }).click()

  // The instructor's course is in the catalogue; add a second instructor to it.
  await page.getByPlaceholder('Search code or name…').fill('ROB700')
  const row = page.getByRole('row').filter({ hasText: 'ROB700' })
  await expect(row).toContainText('Dr. Nida')
  await row.getByRole('button', { name: 'Edit' }).click()
  // A seeded instructor (the coordinator's own account is in the list too).
  const second = await page.getByLabel('Add instructor').locator('option')
    .filter({ hasText: /^Dr\. (?!Nida)/ }).first().textContent()
  await page.getByLabel('Add instructor').selectOption({ label: second! })
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(row).toContainText(second!)
  await expect(row).toContainText('Dr. Nida')

  await page.getByRole('link', { name: 'Dashboard' }).click()
  await page.getByRole('button', { name: 'Generate schedule' }).click()
  await expect(page.locator('.alert').filter({ hasText: /Schedule #\d+/ }))
    .toContainText('83 of 83 classes placed')

  // The instructor sees the whole timetable, read-only.
  await teacher.getByRole('link', { name: 'Timetable' }).click()
  await expect(teacher.locator('table.timetable')).toBeVisible()
  await expect(teacher.locator('.event').filter({ hasText: 'ROB700' }).first()).toBeVisible()
  await expect(teacher.locator('.event:not(.event-cont)')).toHaveCount(83)
  await expect(teacher.getByRole('button', { name: 'Find fixes' })).toHaveCount(0)
  await expect(teacher.getByRole('button', { name: 'Generate schedule' })).toHaveCount(0)
})

test('course edit: nothing changes until the coordinator approves', async ({ page, browser }) => {
  seed('--tight')
  const teacher = await (await browser.newContext()).newPage()
  await signIn(teacher, 'nida.teacher@e2e.test', 'Dr. Nida')
  await addCourse(teacher, 'ROB700', 'Robotics Studio')
  await teacher.getByRole('button', { name: 'Create course' }).click()
  await expect(card(teacher, 'ROB700')).toContainText('30 students')

  await card(teacher, 'ROB700').getByRole('button', { name: 'Edit ROB700' }).click()
  await teacher.getByLabel('Expected students').fill('75')
  await teacher.getByLabel('Session type').selectOption('lab')
  await teacher.getByRole('button', { name: 'Send for approval' }).click()
  const note = card(teacher, 'ROB700').locator('.pending-note')
  await expect(note).toContainText('Session type: lecture → lab')
  await expect(note).toContainText('Expected students: 30 → 75')
  await expect(card(teacher, 'ROB700')).toContainText('30 students')    // not applied yet

  await signInAsCoordinator(page)
  await page.getByRole('link', { name: 'Requests' }).click()
  const request = page.getByRole('region', { name: 'Request for ROB700' })
  await expect(request).toContainText('Dr. Nida asks to change ROB700')
  await expect(request.getByRole('row').filter({ hasText: 'Expected students' })).toContainText('3075')
  await request.getByRole('button', { name: 'Approve' }).click()
  await expect(page.getByText('No requests waiting.')).toBeVisible()

  await page.getByRole('link', { name: 'Courses' }).click()
  await page.getByPlaceholder('Search code or name…').fill('ROB700')
  const row = page.getByRole('row').filter({ hasText: 'ROB700' })
  await expect(row).toContainText('lab')
  await expect(row.getByRole('cell', { name: '75', exact: true })).toBeVisible()

  await teacher.reload()
  await expect(card(teacher, 'ROB700')).toContainText('75 students')
  await expect(card(teacher, 'ROB700').locator('.pending-note')).toHaveCount(0)

  // A rejected request leaves the course alone.
  await card(teacher, 'ROB700').getByRole('button', { name: 'Edit ROB700' }).click()
  await teacher.getByLabel('Name').fill('Robotics Workshop')
  await teacher.getByRole('button', { name: 'Send for approval' }).click()
  await expect(card(teacher, 'ROB700').locator('.pending-note')).toContainText('Robotics Workshop')
  await page.getByRole('link', { name: 'Requests' }).click()
  await page.getByRole('region', { name: 'Request for ROB700' })
    .getByRole('button', { name: 'Reject' }).click()
  await expect(page.getByText('No requests waiting.')).toBeVisible()
  await teacher.reload()
  await expect(card(teacher, 'ROB700')).toContainText('Robotics Studio')
  await expect(card(teacher, 'ROB700').locator('.pending-note')).toHaveCount(0)
})
