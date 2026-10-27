import { expect, test } from '@playwright/test'

test('create, import, run with live log, clear needs-you, build', async ({ page }) => {
  await page.goto('http://127.0.0.1:8765/?token=e2e-token')
  await page.getByLabel(/title/i).fill('Smoke')
  await page.getByLabel(/game folder/i).fill(process.env.GT_FIXTURE_GAME!)
  await page.getByRole('button', { name: /create project and import/i }).click()
  await expect(page).toHaveURL(/\/p\/smoke\/run$/)
  await page.getByRole('link', { name: 'Settings', exact: true }).click()
  await expect(page).toHaveURL(/\/p\/smoke\/settings\/game$/)
  await page.getByRole('link', { name: 'Pipeline and runners' }).click()
  await Promise.all([
    page.waitForResponse((r) => r.url().endsWith('/api/projects/smoke') && r.request().method() === 'PATCH' && r.ok()),
    page.getByLabel(/draft runner/i).selectOption('fake'),
  ])
  await page.getByRole('link', { name: 'Text box and parser' }).click()
  await page.getByLabel('Characters per line').fill('123')
  await page.getByRole('link', { name: 'Style guide' }).click()
  await expect(page.getByRole('alertdialog', { name: 'Discard unsaved changes?' })).toBeVisible()
  await page.getByRole('button', { name: 'Stay' }).click()
  await expect(page.getByLabel('Characters per line')).toHaveValue('123')
  await page.getByRole('link', { name: 'Style guide' }).click()
  await page.getByRole('button', { name: 'Discard' }).click()
  await expect(page).toHaveURL(/settings\/style-guide$/)

  await page.setViewportSize({ width: 1100, height: 800 })
  await page.getByRole('link', { name: /^Characters/ }).click()
  await page.getByRole('button', { name: 'New character' }).click()
  const boxJp1100 = await page.getByLabel('Japanese name').boundingBox()
  const boxSpk1100 = await page.getByLabel('Speaker name').boundingBox()
  expect(boxJp1100).not.toBeNull()
  expect(boxSpk1100).not.toBeNull()
  expect(boxSpk1100!.y).toBeGreaterThan(boxJp1100!.y)

  await page.setViewportSize({ width: 1700, height: 800 })
  const boxJp1700 = await page.getByLabel('Japanese name').boundingBox()
  const boxSpk1700 = await page.getByLabel('Speaker name').boundingBox()
  expect(boxJp1700).not.toBeNull()
  expect(boxSpk1700).not.toBeNull()
  expect(boxSpk1700!.y).toBeCloseTo(boxJp1700!.y, 0)
  expect(boxSpk1700!.x).toBeGreaterThan(boxJp1700!.x)

  await page.setViewportSize({ width: 1280, height: 720 })
  await page.getByRole('link', { name: 'Run', exact: true }).click()
  await page.getByRole('button', { name: 'Run pipeline' }).click()
  await expect(page.getByRole('heading', { name: 'Live log' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'File list' })).toBeVisible()
  await page.getByRole('button', { name: 'Verbose' }).click()
  await expect(page.getByText(/Chunk 1 of 1 sent/)).toBeVisible()
  await expect(page.getByText(/100 tokens in/).first()).toBeVisible()
  // The UI-created project uses the default parser_config, which gives 6 lines (no name tag or select choice).
  // The voice-tag line fails QC because the fake drops [[T0]], so 5 are accepted.
  await expect(page.getByText('Accepted 5 lines')).toBeVisible()
  // the page does not scroll; the log and the file list do
  expect(await page.locator('main').evaluate((el) => el.scrollHeight <= el.clientHeight)).toBe(true)
  await page.getByRole('link', { name: /needs you/i }).click()
  await expect(page.getByRole('region', { name: 'Line detail' }).getByText(/Missing voice tag: /)).toBeVisible()
  await page.getByRole('textbox', { name: 'Translation' }).fill('[[T0]]EN fixed')
  await page.getByRole('button', { name: 'Approve and next' }).click()
  await expect(page.getByText(/Nothing needs you/)).toBeVisible()
  await page.getByRole('link', { name: 'All lines' }).click()
  await page.getByRole('textbox', { name: /^English, line/ }).first().click()
  const pane = page.getByRole('complementary', { name: 'Line inspector' })
  await expect(pane).toBeVisible()
  expect((await pane.boundingBox())?.width).toBeCloseTo(360, 0)
  await page.getByRole('link', { name: 'Logs' }).click()
  await expect(page.getByRole('heading', { name: 'Logs' })).toBeVisible()
  const runs = page.getByRole('region', { name: 'Run list' })
  await expect(runs.getByRole('button', { name: /Draft, 1 file/ })).toContainText('Finished')
  const detail = page.getByRole('region', { name: 'Run detail' })
  await detail.getByRole('button', { name: 'Verbose' }).click()
  await expect(detail.getByText(/Chunk 1 of 1 sent/)).toBeVisible()
  // the page does not scroll; the run list and the entries do
  expect(await page.locator('main').evaluate((el) => el.scrollHeight <= el.clientHeight)).toBe(true)
  await page.getByRole('link', { name: 'Patch' }).click()
  await expect(page.getByText(/5 accepted by the pipeline/)).toBeVisible()
  await expect(page.getByText('1 approved by you')).toBeVisible() // the line fixed in Needs you
  // Building needs Xp3Pack.exe from tools/, which only runs on Windows.
  if (process.platform === 'win32') {
    await page.getByRole('button', { name: 'Build' }).click()
    await expect(page.getByText(/patch\.xp3/)).toBeVisible()
  }
})
