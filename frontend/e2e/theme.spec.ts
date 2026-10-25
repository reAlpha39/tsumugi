/// <reference lib="dom" />
import { expect, test } from '@playwright/test'

test('survives a reload and toggles theme background colors', async ({ page }) => {
  await page.goto('http://127.0.0.1:8765/?token=e2e-token')
  const themeGroup = page.getByRole('group', { name: 'Theme' })

  await themeGroup.getByRole('button', { name: 'Dark' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')

  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')

  const darkBg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor)
  expect(darkBg).toBe('rgb(17, 21, 28)')

  await themeGroup.getByRole('button', { name: 'Light' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')

  const lightBg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor)
  expect(lightBg).toBe('rgb(238, 241, 244)')
})

test('follows system prefers-color-scheme on first load', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark' })
  await page.goto('http://127.0.0.1:8765/?token=e2e-token')
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')

  const darkBg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor)
  expect(darkBg).toBe('rgb(17, 21, 28)')
})
