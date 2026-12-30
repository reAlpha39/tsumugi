import { expect, test as setup } from '@playwright/test'

// The project every layout test reads. It is made once, before the tests start, because they run side by side: a test
// that changes it would change it under the others, so answer a changed project with page.route instead.
setup('seed the layout project', async ({ page }) => {
  await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
  await page.goto('/new')
  await page.getByLabel(/title/i).fill('Layout')
  await page.getByLabel(/game folder/i).fill(process.env.GT_FIXTURE_GAME!)
  await page.getByLabel('Game exe').fill('game.exe')
  await page.getByText('More options').click()
  await page.getByLabel('Raw scripts folder').fill(process.env.GT_FIXTURE_SCRIPTS!)
  await page.getByRole('button', { name: 'Create project' }).click()
  await page.getByRole('link', { name: 'Open project' }).click()
  await expect(page).toHaveURL(/\/p\/layout\/overview$/)
  const boxSize = await page.request.patch('/api/projects/layout', { headers: { origin: 'http://127.0.0.1:8765' }, data: { chars_per_line: 46 } })
  expect(boxSize.ok()).toBeTruthy()
  await page.goto('/p/layout/settings/pipeline')
  await Promise.all([
    page.waitForResponse(r => r.url().endsWith('/api/projects/layout') && r.request().method() === 'PATCH' && r.ok()),
    page.getByLabel(/draft runner/i).selectOption('fake'),
  ])
  const start = await page.request.post('/api/projects/layout/pipeline', { headers: { origin: 'http://127.0.0.1:8765' }, data: { scope: {}, options: {} } })
  expect(start.ok(), await start.text()).toBeTruthy()
  const { id } = await start.json()
  let status = ''
  await expect.poll(async () => {
    const response = await page.request.get(`/api/projects/layout/jobs/${id}`)
    expect(response.ok()).toBeTruthy()
    status = (await response.json()).status
    return status
  }, { timeout: 60000 }).not.toMatch(/^(queued|running|paused)$/)
  expect(status).toBe('done')
  const sample = await page.request.post('/api/projects/layout/spot-check/sample', { headers: { origin: 'http://127.0.0.1:8765' } })
  expect(sample.ok()).toBeTruthy()
  const character = await page.request.post('/api/projects/layout/characters', { headers: { origin: 'http://127.0.0.1:8765' }, data: { name_jp: '可子' } })
  expect(character.ok()).toBeTruthy()
})
