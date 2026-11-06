import { expect, test } from '@playwright/test'

for (const theme of ['light', 'dark']) {
  test(`assistant panel: ask, follow a line link, reload, switch mode, clear (${theme})`, async ({ page }) => {
    await page.addInitScript((t) => localStorage.setItem('gt-theme', t), theme)
    await page.goto('http://127.0.0.1:8765/new?token=e2e-token')
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme)
    await page.getByLabel(/title/i).fill(`Assistant ${theme}`)
    await page.getByLabel(/game folder/i).fill(process.env.GT_FIXTURE_GAME!)
    await page.getByLabel('Game exe').fill('game.exe')
    await page.getByText('More options').click()
    await page.getByLabel('Raw scripts folder').fill(process.env.GT_FIXTURE_SCRIPTS!)
    await page.getByRole('button', { name: 'Create project' }).click()
    await page.getByRole('link', { name: 'Open project' }).click()
    await expect(page).toHaveURL(new RegExp(`/p/assistant-${theme}/overview$`))

    await page.getByRole('button', { name: 'Assistant' }).click()
    const panel = page.getByRole('dialog', { name: 'Assistant' })
    await panel.getByLabel('Message').fill('find line 1')
    await panel.getByRole('button', { name: 'Send' }).click()
    await expect(panel.getByText(/Search lines · \d+ found/)).toBeVisible()
    const link = panel.getByRole('link', { name: /^Open line #\d+$/ })
    await expect(link).toBeVisible()
    const id = (await link.textContent())!.slice(1)

    await page.reload()
    await expect(panel).toBeVisible()
    await expect(panel.getByText(/Search lines · \d+ found/)).toBeVisible()

    await panel.getByRole('radio', { name: 'Yolo' }).click()
    await expect(panel.getByRole('radio', { name: 'Yolo' })).toBeChecked()
    await panel.getByRole('radio', { name: 'Approval' }).click()
    await expect(panel.getByRole('radio', { name: 'Approval' })).toBeChecked()

    await panel.getByRole('link', { name: `Open line #${id}` }).click()
    await expect(page).toHaveURL(new RegExp(`/p/assistant-${theme}/lines\\?line=${id}$`))
    await expect(page.getByRole('complementary', { name: 'Line inspector' })).toBeVisible()

    await panel.getByRole('button', { name: 'Clear', exact: true }).click()
    await panel.getByRole('button', { name: 'Clear', exact: true }).last().click()
    await expect(panel.getByText(/Search lines/)).toHaveCount(0)
    await expect(panel.getByRole('link', { name: /^Open line #\d+$/ })).toHaveCount(0)
  })
}
