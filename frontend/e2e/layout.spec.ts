import { expect, test, type Locator, type Page, type Route } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { sweep } from './layoutSweep.js'

test('deferred layout checks leave unrelated scrolling visible', async ({ page }) => {
  await page.setContent(`<div style="width:50px;overflow-x:auto"><div data-testid="message-text" style="width:100px">message</div></div>
    <div style="width:50px;overflow-x:auto"><div style="width:100px">unrelated</div></div>`)
  const problems = await sweep(page)
  expect(problems.some(p => p.includes('message'))).toBe(true)
  expect(problems.some(p => p.includes('unrelated'))).toBe(true)
  await page.setContent(`<div style="width:50px;overflow-x:auto"><div class="min-w-[890px]" style="width:100px">line grid</div></div>
    <div style="width:50px;overflow-x:auto"><div style="width:100px">unrelated</div></div>`)
  const linesProblems = await sweep(page, 'lines')
  expect(linesProblems.some(p => p.includes('line grid'))).toBe(false)
  expect(linesProblems.some(p => p.includes('unrelated'))).toBe(true)
})

test('sweep ignores visually hidden labels while checking visible text', async ({ page }) => {
  await page.setContent(`<style>.sr-only { position:absolute; width:1px; height:1px; padding:0; margin:-1px; overflow:hidden; clip-path:inset(50%); white-space:nowrap; border-width:0 }</style>
    <a style="position:relative;display:block;height:32px"><span class="sr-only" style="top:16px">Triage</span><span style="position:absolute;top:0;right:0">29</span></a>
    <a style="display:block;width:50px">wrapped link words</a>`)
  const problems = await sweep(page)
  expect(problems.some(p => p.includes('Triage'))).toBe(false)
  expect(problems.some(p => p.includes('wrapped link words'))).toBe(true)
})

test('character rows allow separate labels but still detect wrapped labels and ordinary buttons', async ({ page }) => {
  await page.setContent(`<button data-layout-multiline><div>English name</div><div>Japanese name</div></button>
    <button data-layout-multiline><div style="width:40px">wrapped character name</div></button>
    <button style="width:40px">wrapped ordinary button</button>`)
  const problems = await sweep(page)
  expect(problems.some(p => p.includes('English name'))).toBe(false)
  expect(problems.some(p => p.includes('wrapped character name'))).toBe(true)
  expect(problems.some(p => p.includes('wrapped ordinary button'))).toBe(true)
})

test('proposal rows allow their separate title and subtitle but catch a wrapped title', async ({ page }) => {
  await page.setContent(`<button data-layout-multiline><div><span>Term</span><span>Drift</span></div><span>Translation</span></button>
    <button data-layout-multiline><div><span style="display:block;width:40px">wrapped proposal title</span></div><span>Translation</span></button>`)
  const problems = await sweep(page)
  expect(problems.some(p => p.includes('TermDriftTranslation'))).toBe(false)
  expect(problems.some(p => p.includes('wrapped proposal title'))).toBe(true)
})

test('sweep lets a row of the Decision list wrap, and nothing else in or beside the list', async ({ page }) => {
  await page.setContent(`<div role="region" aria-label="Decision list">
      <a style="display:block;width:50px">wrapped decision row</a><button style="width:40px">wrapped list button</button></div>
    <a style="display:block;width:50px">wrapped outside link</a>`)
  const problems = await sweep(page)
  expect(problems.some(p => p.includes('wrapped decision row'))).toBe(false)
  // By its start: the same button also says "button overflow".
  expect(problems.some(p => p.startsWith('wrapped button "wrapped list button"'))).toBe(true)
  expect(problems.some(p => p.includes('wrapped outside link'))).toBe(true)
})

test('sweep detects overflow and wrapped text while allowing the message floor', async ({ page }) => {
  await page.setViewportSize({ width: 500, height: 900 })
  await page.setContent(`<div style="width:600px">wide</div>
    <div style="width:50px;overflow-x:auto"><div style="width:100px">scroll</div></div>
    <div style="width:50px;overflow-x:auto;font-size:9px"><div data-testid="message-text" style="width:100px">message</div></div>
    <button style="width:40px;height:20px;white-space:nowrap;overflow:hidden">clipped button</button>
    <a style="display:block;width:50px">wrapped link words</a>`)
  const problems = await sweep(page)
  expect(problems.some(p => p.includes('document'))).toBe(true)
  expect(problems.some(p => p.includes('scroll'))).toBe(true)
  expect(problems.some(p => p.includes('message'))).toBe(false)
  expect(problems.some(p => p.includes('clipped button'))).toBe(true)
  expect(problems.some(p => p.includes('wrapped link words'))).toBe(true)
})

import { SECTION_GROUPS } from '../src/components/settings/sections.js'

export const PAGES: { path: string; name: string }[] = [
  { path: '/', name: 'projects' },
  { path: '/new', name: 'new project' },
  { path: '/settings/access', name: 'host and access outside a project' },
  ...['overview', 'pipeline', 'triage', 'spot-check', 'reference', 'lines', 'patch', 'logs'].map(id => ({
    path: `/p/layout/${id}`, name: id,
  })),
  { path: '/p/layout/reference?tab=glossary', name: 'reference glossary' },
  { path: '/p/layout/reference?tab=characters', name: 'reference characters' },
  { path: '/p/layout/reference?tab=style-guide', name: 'reference style guide' },
  { path: '/p/layout/reference?tab=audit', name: 'reference audit' },
  { path: '/p/layout/reference?tab=routes', name: 'reference routes' },
  ...SECTION_GROUPS.flatMap(group => group.items.map(item => ({ path: `/p/layout/settings/${item.id}`, name: `settings ${item.label}` }))),
]

const INSPECTOR_WIDTHS = [896, 1024, 1280, 1440]

test('layout sweep includes Projects and all required widths', () => {
  expect(INSPECTOR_WIDTHS).toEqual([896, 1024, 1280, 1440])
  expect(PAGES.map(page => page.path)).toContain('/')
})

/** 25 made-up routes: 2 wait, 3 are finished (one has lines to review), and a script is in no route. */
function runRoutesAnswer() {
  const scripts: { id: number; left: number; review: number; polish: number; both: number; blocks: boolean }[] = []
  const route = (name: string, before: string[], left: number, over: { review?: number; polish?: number; both?: number; blocks?: boolean } = {}) => {
    const id = scripts.length + 1
    scripts.push({ id, left, review: 0, polish: 0, both: 0, blocks: false, ...over })
    return { name, before, scripts: [id] }
  }
  const routes = [
    route('Common', [], 0),
    route('Aki', ['Common'], 123456, { review: 200, polish: 100, both: 250, blocks: true }),
    route('Haru', ['Common'], 98765, { blocks: true }),
    route('AkiHaruEpilogueCommonAkiHaruEpilogueCommonAkiHaruEpilogue', [], 654321),
    ...Array.from({ length: 17 }, (_, i) => route(`Aki and Haru after the common days, part ${i + 1}`, [], 40000 + i)),
    route('Epilogue', ['Aki', 'Haru'], 2500),
    route('Epilogue of Aki and Haru, after both of the common days', ['Aki', 'Haru', 'Common'], 1),
    route('Haru after the Epilogue', [], 0, { review: 1200, both: 1200 }),
    route('Aki before the common days', [], 0),
  ]
  scripts.push({ id: scripts.length + 1, left: 400, review: 0, polish: 0, both: 0, blocks: false })
  return { routes, route_review: true, scripts }
}

/** Made-up Overview: 24 routes, nine of them side by side, 40 scripts (3 in no route) and 12 usage rows. */
function overviewAnswer() {
  const files = Array.from({ length: 40 }, (_, i) => ({
    id: 101 + i, path: `scenario/chapter_${101 + i}.ks`, lines: 120, done: i < 17 ? 20 : 90, drafted: i < 17 ? 10 : 20, triage: 1 + (i % 4),
  }))
  Object.assign(files[20], { lines: 10_446, done: 10_416 }) // Route 4: as many lines as a long route really has
  const names = ['Common', ...Array.from({ length: 23 }, (_, i) => `Route ${i + 1}`)]
  names[2] = 'A route with a long made-up name that goes on to sixty letter'
  // Common reads 17 scripts, so the page opens on it and its table scrolls; the last three routes have none yet.
  const routes = names.map((name, i) => ({
    name,
    before: i === 0 ? [] : i <= 9 ? ['Common'] : [names[i - 9]],
    scripts: i === 0 ? files.slice(0, 17).map(file => file.id) : i <= 20 ? [117 + i] : [],
  }))
  const usage = Array.from({ length: 12 }, (_, i) => ({
    id: `runner:${i}`, label: `a-made-up-runner-with-a-long-name-${i}`, detail: null, kind: 'api', stages: ['draft', 'review', 'fluency'],
    calls: 100, tokens_in: 12_345_678, tokens_out: 234_567, cost: 1.5, cost_label: null,
  }))
  return {
    files, routes,
    usage: { totals: { runs: 12, run_seconds: 98_765, tokens_in: 148_148_136, tokens_out: 2_814_804, cost: 18, cost_complete: false }, rows: usage },
    waiting: [
      { kind: 'triage', count: 131, reason: null }, { kind: 'reference', count: 12, reason: null },
      { kind: 'spot_check', count: 40, reason: null }, { kind: 'patch', count: null, reason: 'not_built' },
    ],
    last_run: {
      id: 7, status: 'done', pausing: false, created_at: '2027-01-01T08:00:00Z', started_at: '2027-01-01T08:00:01Z',
      finished_at: '2027-01-01T09:30:00Z', lines: 4800, tokens_in: 12_345_678, tokens_out: 234_567,
    },
  }
}

async function openOverview(page: Page) {
  await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
  await page.route('**/api/projects/layout/overview', route => route.fulfill({ json: overviewAnswer() }))
  await page.goto('/p/layout/overview')
  await expect(page.getByRole('region', { name: 'Route map' }).getByRole('button')).toHaveCount(24)
}

test.describe('layout sweep', () => {
  // A test can end while a faked answer still waits for the real one; its error would fail the worker's next test.
  test.afterEach(({ page }) => page.unrouteAll({ behavior: 'ignoreErrors' }))

  for (const theme of ['light', 'dark']) {
    for (const width of [896, 1440]) {
      test(`Usage compact table in ${theme} at ${width}px`, async ({ page }) => {
        await page.setViewportSize({ width, height: 900 })
        await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
        const reset = new Date(Date.now() + 12 * 60 * 60_000 + 44 * 60_000).toISOString()
        const weekly = { name: 'Weekly Limit Remaining', remaining_percent: 3, resets_at: reset }
        const fiveHour = { name: 'Five Hour Limit Remaining', remaining_percent: 0, resets_at: '2020-01-01T00:00:00Z' }
        const full = {
          groups: [
            { name: 'Gemini Models', limits: [weekly, fiveHour] },
            { name: 'Claude and GPT models', limits: [{ ...weekly, remaining_percent: 100 }, { ...fiveHour, remaining_percent: 100 }] },
            { name: 'Gemini 4 Argon', limits: [{ ...weekly, name: 'Gemini 4 Argon Weekly Limit', remaining_percent: 81 }] },
          ],
          checked_at: new Date().toISOString(), stale: false, error: null,
        }
        await page.route('**/api/settings/agy-usage*', route => route.fulfill({ json: route.request().url().includes('refresh=true')
          ? { ...full, groups: [{ name: 'Unfamiliar models', limits: [{ ...weekly, name: 'New daily allowance', remaining_percent: 11.5 }] }] }
          : full }))
        await page.goto('/p/layout/triage')
        await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
        await page.getByRole('button', { name: 'Usage', exact: true }).click()
        const panel = page.getByRole('dialog', { name: 'Usage' })
        await expect(panel.getByRole('cell').filter({ hasText: /%$/ })).toHaveCount(5)
        await expect(panel.getByRole('columnheader', { name: 'Resets in' })).toBeVisible()
        await expect(panel.getByRole('cell', { name: '0%', exact: true })).toBeVisible()
        const bounds = await panel.evaluate(el => {
          const rect = el.getBoundingClientRect()
          const style = getComputedStyle(el)
          return { left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom, width: rect.width, viewportWidth: innerWidth, viewportHeight: innerHeight, overflow: el.scrollWidth - el.clientWidth, fontSize: style.fontSize, radius: style.borderRadius, shadow: style.boxShadow }
        })
        expect(bounds.left).toBe(width === 1440 ? 220 : 68)
        expect(bounds.width).toBe(360)
        expect(bounds.top).toBeGreaterThanOrEqual(0)
        expect(bounds.right).toBeLessThanOrEqual(bounds.viewportWidth)
        expect(bounds.bottom).toBeLessThanOrEqual(bounds.viewportHeight)
        expect(bounds.overflow).toBeLessThanOrEqual(1)
        expect(bounds.fontSize).toBe('13px')
        expect(bounds.radius).toBe('10px')
        expect(bounds.shadow).toBe('none')
        expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(2)
        await expect(panel.getByRole('button', { name: 'Refresh' })).toBeInViewport()
        await expect(panel.getByRole('button', { name: 'Close usage' })).toBeInViewport()
        await page.screenshot({ path: `/tmp/agy-usage-${theme}-${width}.png` })
        await panel.getByRole('button', { name: 'Refresh' }).click()
        await expect(panel.getByRole('cell').filter({ hasText: /%$/ })).toHaveCount(1)
        await expect(panel.getByText('Gemini Models', { exact: true })).toHaveCount(0)
        await expect(panel.getByText('Claude and GPT models')).toHaveCount(0)
        await expect(panel.getByText('Gemini 4 Argon')).toHaveCount(0)
        await expect(panel.getByText('Unfamiliar models')).toBeVisible()
        await expect(panel.getByText('New daily allowance')).toBeVisible()
        await panel.getByRole('button', { name: 'Close usage' }).click()
        await expect(panel).toHaveCount(0)
        await expect(page.getByRole('button', { name: 'Usage', exact: true })).toBeFocused()
      })
    }
  }

  for (const theme of ['light', 'dark']) {
    for (const width of [390, 896, 1440]) {
      test(`an action's error and success toasts fit and can be dismissed in ${theme} at ${width}px`, async ({ page }) => {
        await page.setViewportSize({ width, height: 900 })
        await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
        const detail = 'Could not save. E:\\very\\long\\path\\without\\spaces\\' + 'x'.repeat(120)
        await page.route('**/api/settings/base-style-guide', route =>
          route.request().method() === 'PUT' ? route.fulfill({ status: 500, json: { detail } }) : route.continue())
        await page.goto('/p/layout/settings/base-style-guide')
        await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
        await page.getByRole('textbox', { name: 'Base style guide' }).fill('Keep honorifics.')
        const save = page.getByRole('button', { name: 'Save base style guide' })
        await save.click()
        const region = page.getByRole('region', { name: 'Notifications' })
        await expect(region.getByRole('alert')).toHaveCount(1)
        await expect(region.getByRole('alert')).toContainText('Could not save.')
        const box = await region.boundingBox()
        expect(box).not.toBeNull()
        expect(box!.x).toBeGreaterThanOrEqual(0)
        expect(box!.x + box!.width).toBeLessThanOrEqual(width)
        expect(box!.y + box!.height).toBeLessThanOrEqual(900)
        expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
        await region.getByRole('button', { name: 'Dismiss' }).click()
        await expect(region).toHaveCount(0)
        await expect(save).toBeVisible()
        await expect(save).toBeEnabled()

        // The same button, answered: a success toast in the same place.
        await page.route('**/api/settings/base-style-guide', route =>
          route.request().method() === 'PUT' ? route.fulfill({ json: { text: 'Keep honorifics.', default_text: 'x', is_default: false } }) : route.continue())
        await save.click()
        const answer = region.getByRole('status')
        await expect(answer).toHaveText('Saved.')
        await expect(answer.locator('[data-tone="success"]')).toBeVisible()
        const said = await region.boundingBox()
        expect(said!.y).toBe(box!.y)
        expect(said!.width, 'as wide as its text').toBeLessThan(box!.width)
        expect(width - said!.x - said!.width, 'on the right edge of the page').toBe(width === 390 ? 8 : 20)
      })
    }
  }

  test('Usage wraps unfamiliar names and scrolls in a short viewport', async ({ page }) => {
    await page.setViewportSize({ width: 896, height: 460 })
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    const group = 'Unfamiliar' + 'longgroup'.repeat(15)
    const name = 'Unfamiliar' + 'longlimit'.repeat(12)
    await page.route('**/api/settings/agy-usage*', route => route.fulfill({ json: {
      groups: [{ name: group, limits: Array.from({ length: 12 }, (_, i) => ({ name: `${name} ${i}`, remaining_percent: 50, resets_at: '2099-01-01T00:00:00Z' })) }],
      checked_at: '2026-11-13T12:00:00Z', stale: false, error: null,
    } }))
    await page.goto('/p/layout/triage')
    await page.getByRole('button', { name: 'Usage', exact: true }).click()
    const panel = page.getByRole('dialog', { name: 'Usage' })
    await expect(panel.getByText(group, { exact: true })).toBeVisible()
    await expect(panel.getByRole('cell').filter({ hasText: /%$/ })).toHaveCount(12)
    const measured = await panel.evaluate(el => {
      const body = el.querySelector('table')!.closest('.overflow-y-auto')!
      const rect = el.getBoundingClientRect()
      return { top: rect.top, bottom: rect.bottom, height: innerHeight, overflow: el.scrollWidth - el.clientWidth, bodyOverflow: body.scrollWidth - body.clientWidth, scrolls: body.scrollHeight > body.clientHeight }
    })
    expect(measured.top).toBeGreaterThanOrEqual(0)
    expect(measured.bottom).toBeLessThanOrEqual(measured.height)
    expect(measured.overflow).toBeLessThanOrEqual(1)
    expect(measured.bodyOverflow).toBeLessThanOrEqual(1)
    expect(measured.scrolls).toBe(true)
    await panel.getByRole('cell', { name: `${name} 11`, exact: true }).scrollIntoViewIfNeeded()
    await expect(panel.getByRole('cell', { name: `${name} 11`, exact: true })).toBeInViewport()
    await expect(panel.getByRole('button', { name: 'Refresh' })).toBeInViewport()
    await expect(panel.getByRole('button', { name: 'Close usage' })).toBeInViewport()
    await panel.getByRole('button', { name: 'Refresh' }).click()
    await panel.getByRole('button', { name: 'Close usage' }).click()
    await expect(panel).toHaveCount(0)
  })

  for (const theme of ['light', 'dark']) {
    for (const width of [896, 1440]) {
      test(`Logs shows a Reference and an Extract run in ${theme} at ${width}px`, async ({ page }) => {
        await page.setViewportSize({ width, height: 900 })
        await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
        const at = '2026-12-11T01:00:00Z'
        const item = (id: number, kind: string, status: string) => ({
          id, kind, stage: kind, status, created_at: at, started_at: at, finished_at: '2026-12-11T01:04:00Z',
          runner: 'vertex-deepseek-4.1-flash', files: 0, lines: 0, failed_chunks: 0, accepted: null,
        })
        const detail = (id: number, kind: string, status: string, summary: object, log: object[] = []) => ({
          id, kind, stage: kind, status, chunks_done: 3, chunks_total: 21, created_at: at, started_at: at,
          finished_at: '2026-12-11T01:04:00Z', log, summary, runner: { name: 'vertex-deepseek-4.1-flash' },
          stats: { lines_processed: 0, accepted: 0, retries: 0, tokens_in: 120000, tokens_out: 8000, avg_latency_ms: 21000 },
          files: [], stages: [], quota: null,
        })
        const unreadable = ['setup', 'room_click_h_' + 'nana'.repeat(12)]
        const jobs: Record<number, object> = {
          2: detail(2, 'extract', 'done', { import: { new: 750, kept: 36409, moved: 0, orphaned: 0, unreadable } }),
          1: detail(1, 'prepare', 'done_with_errors',
            { asked: 1200, proposed: 14, declined: 2, judge: { asked: 9, accepted: 5, edited: 1, flagged: 2, failed: 1 } },
            [{ line_ids: [], error: 'Request failed: HTTP 429 ' + 'quota '.repeat(30) }]),
        }
        await page.route('**/api/projects/layout/jobs?*', route => route.fulfill({
          json: { items: [item(2, 'extract', 'done'), item(1, 'prepare', 'done_with_errors')], total: 2 } }))
        await page.route(/\/api\/projects\/layout\/jobs\/\d+\/log/, route => route.fulfill({ json: [] }))
        await page.route(/\/api\/projects\/layout\/jobs\/\d+$/, route =>
          route.fulfill({ json: jobs[Number(route.request().url().split('/').pop())] }))
        for (const run of [2, 1]) {
          await page.goto(`/p/layout/logs?run=${run}`)
          await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
          await expect(page.getByText(run === 2 ? 'Orphaned' : '5 accepted, 1 edited, 2 flagged, 1 failed')).toBeVisible()
          expect(await sweep(page)).toEqual([])
        }
      })
    }
  }

  test('log prose stays whole while paths wrap inside a narrow pane', async ({ page }) => {
    await page.setViewportSize({ width: 896, height: 900 })
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    const word = 'supercalifragilisticexpialidocious'
    const path = 'C:\\' + 'longfolder'.repeat(12) + '\\file.scn'
    const id = 'job_' + 'zQ7'.repeat(40)
    const hex = 'deadbeef'.repeat(16)
    await page.route('**/api/projects/layout/jobs/*/log*', route => route.fulfill({ json: [{
      id: 1, created_at: '2026-10-30T00:00:00Z', stage: 'draft', kind: 'failed', decision: true,
      message: `Message ${word} ${path} (${id}): ${hex}`, line_ids: [], data: { detail: `Detail ${word} ${path} (${id}): ${hex}` },
    }] }))
    await page.goto('/p/layout/pipeline')
    await page.getByRole('button', { name: 'Verbose' }).click()
    const log = page.getByRole('region', { name: 'Live log entries' })
    await expect(log.getByText(path).first()).toBeVisible()
    for (const parent of [log.locator('li > div:first-child > span:nth-child(3)'), log.locator('li p').last()]) {
      const measured = await parent.evaluate((el, word) => {
        const node = [...el.childNodes].find(n => n.nodeType === Node.TEXT_NODE && n.textContent?.includes(word))!
        const start = node.textContent!.indexOf(word)
        const range = document.createRange()
        range.setStart(node, start); range.setEnd(node, start + word.length)
        const wordLines = range.getClientRects().length
        const pathRange = document.createRange()
        pathRange.selectNodeContents(el.querySelector('.wrap-anywhere')!)
        const idRange = document.createRange()
        idRange.selectNodeContents(el.querySelectorAll('.wrap-anywhere')[1])
        const hexRange = document.createRange()
        hexRange.selectNodeContents(el.querySelectorAll('.wrap-anywhere')[2])
        return { wordLines, pathLines: pathRange.getClientRects().length, idLines: idRange.getClientRects().length, hexLines: hexRange.getClientRects().length, overflow: el.scrollWidth - el.clientWidth }
      }, word)
      expect(measured.wordLines).toBe(1)
      expect(measured.pathLines).toBeGreaterThan(1)
      expect(measured.idLines).toBeGreaterThan(1)
      expect(measured.hexLines).toBeGreaterThan(1)
      expect(measured.overflow).toBeLessThanOrEqual(2)
    }
    expect(await log.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(2)
    expect(await sweep(page)).toEqual([])
  })

  test('a log of over 500 rows stays on its newest row: on opening, in every view, and while rows pour in', async ({ page }) => {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    // Tall and short rows in turns of 25, so what is dropped at the top is now taller, now shorter than what is added.
    const row = (id: number) => ({
      id, created_at: '2026-10-30T00:00:00Z', stage: id % 3 ? 'draft' : 'qc', kind: 'kept', decision: id % 2 === 0,
      message: `Entry ${id} ` + 'and more words '.repeat([1, 40, 3, 80, 10, 60, 1][Math.floor(id / 25) % 7]), line_ids: [], data: {},
    })
    await page.route('**/api/projects/layout/jobs/latest', async route => {
      const response = await route.fetch()
      await route.fulfill({ response, json: { ...(await response.json()), status: 'running', finished_at: null } })
    })
    await page.route('**/api/projects/layout/jobs/*/log*', route => {
      const after = Number(new URL(route.request().url()).searchParams.get('after'))
      return route.fulfill({ json: Array.from({ length: Math.min(500, 1200 - after) }, (_, i) => row(after + i + 1)) })
    })
    await page.addInitScript(() => {
      const target = new EventTarget()
      ;(window as unknown as { stream: EventTarget }).stream = target
      window.EventSource = class { addEventListener = target.addEventListener.bind(target); close() {} } as unknown as typeof EventSource
    })
    await page.goto('/p/layout/pipeline')
    const log = page.getByRole('region', { name: 'Live log entries' })
    const newest = () => log.evaluate(el => Math.round(el.scrollHeight - el.scrollTop - el.clientHeight))
    await expect(log.getByText('Entry 1200 ')).toBeVisible()
    await expect.poll(newest).toBe(0)
    for (const name of ['Verbose', 'Decisions', 'QC', 'All', 'Verbose']) {
      await page.getByRole('button', { name, exact: true }).click()
      await expect.poll(newest, name).toBe(0)
    }

    // A notice above the log, or a smaller window, takes height from it.
    const { width, height } = page.viewportSize()!
    await page.setViewportSize({ width, height: height - 120 })
    await expect.poll(newest, 'smaller window').toBe(0)

    await page.evaluate(async rows => {
      const { stream } = window as unknown as { stream: EventTarget }
      while (rows.length) {
        for (const event of rows.splice(0, 25)) stream.dispatchEvent(new MessageEvent('log', { data: JSON.stringify(event) }))
        await new Promise(done => setTimeout(done, 12))
      }
    }, Array.from({ length: 3000 }, (_, i) => row(1201 + i)))
    await expect(page.getByRole('switch', { name: 'Auto-scroll' })).toBeChecked()
    await expect(log.getByText('Entry 4200 ')).toBeVisible()
    expect(await newest()).toBe(0)

    // The owner can still leave the newest row.
    await log.hover()
    await page.mouse.wheel(0, -600)
    await expect(page.getByRole('switch', { name: 'Auto-scroll' })).not.toBeChecked()
  })

  test('quota card and pipeline setting fit in both themes at 896 and 1440', async ({ page }) => {
    const quota = {
      runner: 'agy-gemini-medium',
      resets_at: new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString(),
      fallback: 'deepseek-4-1-1017',
      decided: null,
    }
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    await page.route('**/api/projects/layout/jobs/latest', async route => {
      const response = await route.fetch()
      const job = await response.json()
      await route.fulfill({ response, json: { ...job, status: 'running', quota } })
    })

    for (const theme of ['light', 'dark']) {
      for (const width of [896, 1440]) {
        await page.setViewportSize({ width, height: 900 })
        await page.goto('/p/layout/triage')
        await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
        const card = page.getByRole('status').filter({ hasText: 'agy-gemini-medium has reached its quota.' })
        await expect(card).toBeVisible()
        const bounds = await card.evaluate(el => {
          const { left, right, top, bottom } = el.getBoundingClientRect()
          return { left, right, top, bottom, width: window.innerWidth, height: window.innerHeight }
        })
        expect(bounds.left, `card left at ${width}px in ${theme}`).toBeGreaterThanOrEqual(0)
        expect(bounds.right, `card right at ${width}px in ${theme}`).toBeLessThanOrEqual(bounds.width)
        expect(bounds.top, `card top at ${width}px in ${theme}`).toBeGreaterThanOrEqual(0)
        expect(bounds.bottom, `card bottom at ${width}px in ${theme}`).toBeLessThanOrEqual(bounds.height)
        expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), `triage overflow at ${width}px in ${theme}`).toBeLessThanOrEqual(2)

        await page.goto('/p/layout/settings/pipeline')
        await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
        await expect(page.getByText("When agy's quota runs out")).toBeVisible()
        expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), `pipeline overflow at ${width}px in ${theme}`).toBeLessThanOrEqual(2)
      }
    }
  })

  test('every project page puts its title in the same place', async ({ page }) => {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    for (const [width, left, top] of [[1440, 208 + 20, 20], [390, 16, 48 + 16]]) {
      await page.setViewportSize({ width, height: 900 })
      for (const id of ['overview', 'pipeline', 'triage', 'spot-check', 'reference', 'lines', 'patch', 'logs', 'settings/runners']) {
        await page.goto(`/p/layout/${id}`)
        await page.waitForLoadState('networkidle') // the title of a page that still waits is replaced when its data lands
        const title = page.locator('.text-page').first()
        await expect(title).toBeVisible()
        const box = await title.evaluate(el => ({ left: el.getBoundingClientRect().left, top: el.getBoundingClientRect().top }))
        expect(box, `${id} at ${width}px`).toEqual({ left, top })
      }
    }
  })

  test('a page that still waits for its first read has its title in that place too', async ({ page }) => {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    const reads = { overview: 'overview', pipeline: 'jobs/latest', triage: 'lines?needs_you=true*', 'spot-check': 'spot-check', patch: 'patch/readiness' }
    for (const read of Object.values(reads)) await page.route(`**/api/projects/layout/${read}`, () => {}) // never answered
    for (const [width, left, top] of [[1440, 208 + 20, 20], [390, 16, 48 + 16]]) {
      await page.setViewportSize({ width, height: 900 })
      for (const id of Object.keys(reads)) {
        await page.goto(`/p/layout/${id}`)
        const title = page.locator('[aria-busy="true"] .text-page')
        await expect(title, id).toBeVisible()
        const box = await title.evaluate(el => ({ left: el.getBoundingClientRect().left, top: el.getBoundingClientRect().top }))
        expect(box, `${id} at ${width}px`).toEqual({ left, top })
      }
    }
  })

  test('Overview by route fits in both themes, and only its cards scroll on a desktop window', async ({ page }) => {
    await openOverview(page)
    const map = page.getByRole('region', { name: 'Route map' })
    for (const theme of ['light', 'dark']) {
      await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
      for (const [width, height] of [[390, 844], [896, 900], [1280, 900], [1366, 768], [1440, 900]]) {
        const where = `${width} x ${height} in ${theme}`
        await page.setViewportSize({ width, height })
        // First: the map is laid out again only when its ResizeObserver fired, and an old layout can sweep clean.
        if (width === 896 || width === 1280) {
          await expect.poll(() => map.evaluate(el => el.scrollWidth - el.clientWidth), `map scrolls sideways, ${where}`).toBeGreaterThan(0)
        }
        await expect.poll(() => sweep(page), { message: where }).toEqual([])
        const lineCounts = map.getByText(/^[\d,]+ lines$/)
        await expect(lineCounts, where).toHaveCount(21)
        expect(await lineCounts.evaluateAll(all => all.filter(el => el.scrollWidth > el.clientWidth).map(el => el.textContent)), `line counts cut short, ${where}`).toEqual([])
        if (width === 896) {
          const list = page.getByRole('region', { name: 'Script list' })
          expect(await list.evaluate(el => el.scrollHeight - el.clientHeight), `list scrolls in its card, ${where}`).toBeGreaterThan(0)
          const head = list.getByRole('columnheader', { name: 'Progress' })
          await list.evaluate(el => { el.scrollTop = 100 })
          expect(Math.abs((await head.boundingBox())!.y - (await list.boundingBox())!.y), `header stays, ${where}`).toBeLessThanOrEqual(1)
          await list.evaluate(el => { el.scrollTop = 0 })
          const table = (await list.evaluate(el => el.closest('section')!.getBoundingClientRect().toJSON()))
          const side = (await page.getByRole('complementary').last().boundingBox())!
          expect(table.height, `table card, ${where}`).toBeLessThanOrEqual(620)
          expect(Math.abs(side.y - table.bottom - 12), `right column right below the table, ${where}`).toBeLessThanOrEqual(1)
        }
        if (width >= 1366) {
          expect(await page.locator('main').evaluate(el => el.scrollHeight - el.clientHeight), `page scroll, ${where}`).toBe(0)
        }
      }
    }
    await page.setViewportSize({ width: 390, height: 844 })
    const row = page.getByRole('row').filter({ hasText: 'chapter_103' })
    const name = (await row.getByRole('link').boundingBox())!
    const bar = (await row.getByRole('cell').nth(1).boundingBox())!
    expect(bar.y, 'the bar stands under the name').toBeGreaterThanOrEqual(name.y + name.height - 1)
    await row.scrollIntoViewIfNeeded()
    const box = (await row.boundingBox())!
    await page.mouse.click(box.x + box.width / 2, box.y + box.height - 10)
    await expect(page).toHaveURL(/\/p\/layout\/lines\?file=103$/)
  })

  test('Overview: a row opens its own script from its Triage cell, and the table header stays above the rows', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 })
    await openOverview(page)
    const list = page.getByRole('region', { name: 'Script list' })
    const header = list.getByRole('columnheader', { name: 'Progress' })
    await list.evaluate(el => { el.scrollTop = 100 })
    expect(await list.evaluate(el => el.scrollTop), 'the list overflows').toBe(100)
    const top = (await list.boundingBox())!.y
    const head = (await header.boundingBox())!
    expect(Math.abs(head.y - top), 'header at the top of its card').toBeLessThanOrEqual(1)
    const [x, y] = [head.x + head.width - 10, head.y + head.height / 2]
    expect(await page.evaluate(([x, y]) => document.elementFromPoint(x, y)?.closest('thead') !== null, [x, y]), 'header above the rows').toBe(true)
    await page.mouse.click(x, y)
    await expect(page).toHaveURL(/\/overview$/)

    // By position: the row's link covers the cell, so the click has to land on whatever is on top there.
    const cell = list.getByRole('row').filter({ hasText: 'chapter_108' }).getByRole('cell').nth(3)
    const box = (await cell.boundingBox())!
    await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2)
    await expect(page).toHaveURL(/\/p\/layout\/lines\?file=108$/)
  })

  test('Overview: picking a route does not scroll the page, and in a low window both columns end together', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 620 })
    await openOverview(page)
    const main = page.locator('main')
    expect(await main.evaluate(el => el.scrollHeight - el.clientHeight), 'the page scrolls').toBeGreaterThan(0)
    const card = page.getByRole('region', { name: 'Route map' }).getByRole('button', { name: /^Route 3/ })
    // Partway down, so that a jump either way would show; the card stays in view, so Playwright does not scroll by itself.
    await main.evaluate(el => { el.scrollTop = 60 })
    await expect(card).toBeInViewport({ ratio: 1 })
    await card.click()
    await expect(page.getByRole('heading', { level: 2, name: 'Route 3' })).toBeVisible()
    await expect(page.getByRole('region', { name: 'Script list' }).getByRole('link')).toHaveText(['scenario/chapter_120.ks'])
    expect(await main.evaluate(el => el.scrollTop), 'the page stays where it was').toBe(60)

    await main.evaluate(el => { el.scrollTop = el.scrollHeight })
    const end = await main.evaluate(el => el.getBoundingClientRect().bottom - 20)
    for (const name of ['Route 3', 'Usage']) {
      const bottom = await page.getByRole('region', { name, exact: true }).first().evaluate(el => el.closest('section')!.getBoundingClientRect().bottom)
      expect(Math.abs(bottom - end), `${name} ends at the page's padding`).toBeLessThanOrEqual(1)
    }
  })

  test('a long wait shows grey bars after 0.5 s, and nothing runs off the screen', async ({ page }) => {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    const reads = {
      '/': '**/api/projects', '/p/layout/overview': '**/api/projects/layout/overview', '/p/layout/patch': '**/api/projects/layout/patch/readiness',
      '/p/layout/reference?tab=glossary': '**/api/projects/layout/glossary', '/p/layout/reference?tab=characters': '**/api/projects/layout/characters',
      '/p/layout/reference?tab=style-guide': '**/api/projects/layout/style-guide/history', '/p/layout/reference?tab=audit': '**/api/projects/layout/audit',
      '/p/layout/reference?tab=routes': '**/api/projects/layout/files',
    }
    for (const read of Object.values(reads)) await page.route(read, () => {}) // never answered
    for (const width of [390, 896, 1440]) {
      await page.setViewportSize({ width, height: 900 })
      for (const path of Object.keys(reads)) {
        await page.goto(path)
        const bars = page.locator('.shown-late').first()
        await expect(bars, `${path} at ${width}px`).toBeVisible()
        expect(await bars.evaluate(el => getComputedStyle(el).animationDelay)).toBe('0.5s')
        expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), `${path} at ${width}px`).toBeLessThanOrEqual(0)
      }
    }
  })

  test('empty Triage and Spot-check pages centre their message in both themes and stay on the screen', async ({ page }) => {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    let pool = 0
    await page.route(/\/api\/projects\/layout\/lines\?/, route => route.fulfill({ json: { items: [], total: 0 } }))
    await page.route('**/api/projects/layout/spot-check', route => route.fulfill({ json: { pool, sample: null } }))
    const cases = [['triage', 0, 'Nothing to triage'], ['spot-check', 0, 'Nothing to spot-check yet'], ['spot-check', 38000, 'No sample yet']] as const
    for (const theme of ['light', 'dark']) {
      for (const width of [390, 896, 1440]) {
        await page.setViewportSize({ width, height: 800 })
        for (const [path, waiting, title] of cases) {
          pool = waiting
          await page.goto(`/p/layout/${path}`)
          await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
          const heading = page.getByRole('heading', { level: 2, name: title })
          await expect(heading).toBeVisible()
          const off = await heading.evaluate(el => {
            const card = el.closest('[data-select-scope]')!.getBoundingClientRect(), box = el.parentElement!.parentElement!.getBoundingClientRect(), own = el.getBoundingClientRect()
            return { x: Math.abs((own.left + own.right) / 2 - (card.left + card.right) / 2), y: Math.abs((box.top + box.bottom) / 2 - (card.top + card.bottom) / 2), below: card.bottom - window.innerHeight }
          })
          expect(off.x, `${title} at ${width}px`).toBeLessThanOrEqual(1)
          expect(off.y, `${title} at ${width}px`).toBeLessThanOrEqual(1)
          expect(off.below, `${title} at ${width}px`).toBeLessThanOrEqual(0)
          expect(await sweep(page), `${title} at ${width}px in ${theme}`).toEqual([])
        }
      }
    }
  })

  test('the Re-check QC popup fits the screen, keeps its buttons in view and gives the focus back', async ({ page }) => {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    const samples = Array.from({ length: 10 }, (_, i) => {
      const reason = i % 2 ? 'Too long for box' : 'Glossary'
      return { line_id: i + 1, label: reason, reason, message: i % 2 ? 'Wraps to 4 lines, the box holds 3' : 'Glossary: 体育祭 should be sports festival', translation: 'When the bell rang nobody moved, because every one of us had been waiting for hi' }
    })
    await page.route('**/api/projects/layout/qc/recheck/preview', route => route.fulfill({ json: { checked: 38000, would_send_back: 1240, by_reason: { 'Too long for box': 400, Glossary: 840 }, samples } }))
    for (const theme of ['light', 'dark']) {
      for (const [width, height] of [[390, 640], [896, 600], [1440, 900]]) {
        const at = `${width}px in ${theme}`
        await page.setViewportSize({ width, height })
        await page.goto('/p/layout/triage')
        await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
        const button = page.getByRole('button', { name: 'Re-check QC' })
        await button.click()
        const dialog = page.getByRole('dialog', { name: '1,240 accepted lines fail QC' })
        await expect(dialog.getByRole('listitem')).toHaveCount(10)
        for (const name of ['Close', 'Cancel', 'Move 1,240 lines to Triage']) await expect(dialog.getByRole('button', { name }), `${name} at ${at}`).toBeInViewport({ ratio: 1 })
        expect(await sweep(page), at).toEqual([])
        const list = dialog.getByRole('region', { name: 'Lines that fail QC' })
        await expect(list).toBeFocused()
        await page.keyboard.press('End')
        await expect(dialog.getByText('and 395 more'), `the end of the list is in reach at ${at}`).toBeInViewport({ ratio: 1 })
        await page.keyboard.press('Escape')
        await expect(dialog).toBeHidden()
        await expect(button, at).toBeFocused()
      }
    }
  })

  // These go from the page title straight to level 3. So do the Glossary and Audit lists once they have rows; here they are empty.
  const SKIPS_A_LEVEL = ['host and access outside a project', 'reference characters', 'reference routes']

  test('every page has one main heading, skips no level, and names its browser tab', async ({ page }) => {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    await page.setViewportSize({ width: 1440, height: 900 })
    for (const { path, name } of PAGES) {
      await page.goto(path)
      await page.waitForLoadState('networkidle')
      const levels = await page.locator('h1, h2, h3, h4').evaluateAll(els => els.filter(el => (el as HTMLElement).offsetParent).map(el => Number(el.tagName[1])))
      expect(levels.filter(level => level === 1), `${name}: main headings`).toHaveLength(1)
      if (!SKIPS_A_LEVEL.includes(name)) expect(levels.filter((level, i) => level > (levels[i - 1] ?? 0) + 1), `${name}: skipped levels in ${levels}`).toEqual([])
      const heading = await page.getByRole('heading', { level: 1 }).innerText()
      await expect(page, name).toHaveTitle(`${heading} · ${path.startsWith('/p/') ? 'Layout' : 'Tsumugi'}`)
    }
  })

  for (const theme of ['light', 'dark']) {
    test(`every field's border stands out 3 to 1 from what is around it, at rest and under the pointer, in ${theme}`, async ({ page }) => {
      test.slow()
      await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
      await page.setViewportSize({ width: 1440, height: 900 })
      let checked = 0
      for (const { path, name } of PAGES) {
        await page.goto(path)
        await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
        await page.waitForLoadState('networkidle')
        if (name === 'lines') await page.locator('[data-index="1"]').click()
        const fields = page.locator(':is(input:not([type=checkbox], [type=radio]), select, textarea):visible:enabled')
        for (const field of await fields.all()) {
          for (const hover of [false, true]) {
            if (hover) await field.hover()
            else await page.mouse.move(0, 0)
            const seen = () => field.evaluate((el) => {
              const context = document.createElement('canvas').getContext('2d', { willReadFrequently: true })!
              const luminance = (colour: string) => { // the canvas turns any CSS colour into plain bytes
                context.fillStyle = colour
                context.fillRect(0, 0, 1, 1)
                const [r, g, b] = [...context.getImageData(0, 0, 1, 1).data].map((byte) => {
                  const c = byte / 255
                  return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
                })
                return 0.2126 * r + 0.7152 * g + 0.0722 * b
              }
              let around = el.parentElement
              while (around && getComputedStyle(around).backgroundColor === 'rgba(0, 0, 0, 0)') around = around.parentElement
              const [low, high] = [getComputedStyle(el).borderTopColor, getComputedStyle(around ?? document.body).backgroundColor].map(luminance).sort((a, b) => a - b)
              return (high + 0.05) / (low + 0.05)
            })
            await expect.poll(seen, { message: `${name}: ${await field.evaluate(el => el.outerHTML.slice(0, 160))}${hover ? ' (hover)' : ''}`, timeout: 2000 }).toBeGreaterThanOrEqual(3)
            checked += 1
          }
        }
      }
      expect(checked, 'fields found').toBeGreaterThan(40)
    })
  }

  test('Triage lists glossary lines by term, opens the entry on the page that holds it, and Back returns to the term', async ({ page }) => {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    const real = (await (await page.request.get('/api/projects/layout/lines?limit=1')).json()).items[0]
    const long = '秤事'.repeat(10)
    const terms = [
      { term: long, count: 2, entry_id: 1, target: 'Hakarigoto '.repeat(6).trim(), category: 'concept' },
      { term: '兄さん', count: 1, entry_id: 2, target: 'Nii-san', category: 'person' },
    ]
    const entries = terms.map((t) => ({ id: t.entry_id, source_term: t.term, target_term: t.target, category: t.category, notes: '', kind: 'fixed', source_exclusions: [], note_count: 0, forms: [], owner_ids: [], name_kind: null }))
    await page.route('**/api/projects/layout/glossary', route => route.fulfill({ json: entries }))
    const made = (id: number) => ({ ...real, id, ordinal: id, translation: `English ${id}`, status: 'drafted', qc_status: 'warning', qc_issues: [], reasons: ['Glossary'] })
    const asked: (string | null)[] = []
    await page.route('**/api/projects/layout/triage/counts', route => route.fulfill({ json: { total: 3, groups: [{ key: 'glossary', label: 'Glossary', count: 3 }], terms } }))
    await page.route('**/api/projects/layout/lines?*', route => {
      const term = new URL(route.request().url()).searchParams.get('term')
      asked.push(term)
      const ids = term === long ? [901, 902] : term ? [903] : [901, 902, 903]
      return route.fulfill({ json: { total: ids.length, items: ids.map(made) } })
    })
    await page.route(/\/lines\/90\d\/detail$/, route => {
      const id = Number(route.request().url().match(/90\d/)![0])
      const key = id === 903 ? '兄さん' : long
      return route.fulfill({ json: { line: made(id), before: [], after: [], reasons: [{ kind: 'qc', label: 'Glossary', message: `Glossary: ${key} should be X`, rule: 'GLOSSARY_CONSISTENCY', key, severity: 'warning' }] } })
    })
    await page.route(/\/lines\/90\d\/history$/, route => route.fulfill({ json: { entries: [] } }))
    for (const width of [390, 896, 1440]) {
      await page.setViewportSize({ width, height: 900 })
      await page.goto('/p/layout/triage')
      await page.getByRole('button', { name: 'Glossary 3' }).click()
      const select = page.getByRole('combobox', { name: 'Term' })
      for (const [term, lines, tab] of [[long, 2, 'Glossary'], ['兄さん', 1, 'Characters']] as const) {
        await select.selectOption(term)
        await expect(page.getByText(`${lines} waiting`)).toBeVisible()
        expect(asked.at(-1)).toBe(term)
        if (width === 390) await page.getByRole('region', { name: 'Queue' }).getByRole('button').first().click()
        const link = page.getByRole('link', { name: `Open in ${tab}: ${term}` })
        await expect(link).toBeVisible()
        expect(await sweep(page), `${width} ${tab}`).toEqual([])
        await link.click()
        await expect(page.getByRole('region', { name: `${tab} detail` }).getByText(term).first()).toBeVisible()
        await page.goBack()
        await expect(select).toHaveValue(term)
        expect(asked.at(-1)).toBe(term)
      }
    }
  })

  test('a page whose file an update removed reloads the app and opens', async ({ page }) => {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    await page.goto('/p/layout/overview')
    await expect(page.getByRole('heading', { level: 1, name: 'Overview' })).toBeVisible()
    let documents = 0
    page.on('request', request => { if (request.isNavigationRequest()) documents++ })
    // Until the reload the server is asked for a file it does not have, as an old tab would after an update.
    await page.route('**/assets/ReferencePage-*.js', route => route.continue(documents ? {} : { url: 'http://127.0.0.1:8765/assets/ReferencePage-gone.js' }))
    await page.locator('nav').getByRole('link', { name: /^Reference/ }).click()
    await expect(page.getByRole('heading', { level: 1, name: 'Reference' })).toBeVisible()
    await expect(page).toHaveURL(/\/p\/layout\/reference$/)
    expect(documents).toBe(1)
  })

  test.describe('the keyboard in Triage', () => {
    /** Three lines to triage, made from the seeded one; an approval takes 150 ms and changes nothing on the server. */
    const threeLines = async (page: PwPage) => {
      await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
      const real = (await (await page.request.get('/api/projects/layout/lines?limit=1')).json()).items[0]
      const made = (id: number) => ({ ...real, id, ordinal: id, translation: `English ${id}`, status: 'drafted', needs_you: true, qc_status: 'clean', qc_issues: [], reasons: ['Flag'] })
      const base = '**/api/projects/layout/lines'
      const approved: number[] = []
      const retranslated: number[] = []
      await page.route(`${base}?*`, route => route.fulfill({ json: { total: 3, items: [901, 902, 903].map(made) } }))
      await page.route(new RegExp('/lines/90\\d/detail$'), route => route.fulfill({ json: {
        line: made(Number(route.request().url().match(/90\d/)![0])), before: [], after: [], reasons: [{ kind: 'flag', label: 'Flag', message: 'Check this' }],
      } }))
      await page.route(new RegExp('/lines/90\\d/history$'), route => route.fulfill({ json: { entries: [] } }))
      await page.route(new RegExp('/lines/90\\d/(approve|retranslate)$'), async route => {
        const id = Number(route.request().url().match(/90\d/)![0])
        ;(route.request().url().endsWith('approve') ? approved : retranslated).push(id)
        await new Promise(resolve => setTimeout(resolve, 150))
        await route.fulfill({ json: made(id) })
      })
      await page.goto('/p/layout/triage')
      const box = page.getByRole('textbox', { name: 'Translation' })
      await expect(box).toHaveValue('English 901')
      return { approved, retranslated, box, body: page.getByRole('region', { name: 'Detail body' }) }
    }

    /** 600 ms, four times what a call takes. */
    const holdEnter = async (page: PwPage) => {
      for (let i = 0; i < 20; i++) {
        await page.keyboard.down('Enter') // a second press without a release is the key repeating
        await page.waitForTimeout(30)
      }
      await page.keyboard.up('Enter')
    }

    test('approving with a held Enter approves one line and lands on the next', async ({ page }) => {
      const { approved, box, body } = await threeLines(page)
      await page.getByRole('button', { name: 'Approve and next' }).focus()
      await holdEnter(page)
      await expect(box).toHaveValue('English 902')
      await expect(body).toBeFocused()
      expect(approved).toEqual([901])
      await page.keyboard.press('j')
      await expect(box, 'J still moves on, and is not typed').toHaveValue('English 903')
      await page.keyboard.press('Control+Enter')
      await expect(box).toHaveValue('English 902')
      expect(approved).toEqual([901, 903])
    })

    test('a click on Approve draws no focus ring on the next line', async ({ page }) => {
      const { box, body } = await threeLines(page)
      await page.getByRole('button', { name: 'Approve and next' }).click()
      await expect(box).toHaveValue('English 902')
      await expect(body).toBeFocused()
      expect(await body.evaluate(el => el.matches(':focus-visible'))).toBe(false)
    })

    test('Re-translate gives its button back, and a held Enter does not pay for a second call', async ({ page }) => {
      const { retranslated } = await threeLines(page)
      const button = page.getByRole('button', { name: 'Re-translate' })
      await button.focus()
      await holdEnter(page)
      await expect(button).toBeEnabled()
      await expect(button).toBeFocused()
      expect(retranslated).toEqual([901])
      await page.keyboard.press('Enter')
      await expect.poll(() => retranslated, 'a new press is a new call').toEqual([901, 901])
    })
  })

  test('runner table and popup fit', async ({ page }) => {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    for (const theme of ['light', 'dark']) {
      for (const width of [390, 896, 1440]) {
        const where = `at ${width}px in ${theme}`
        await page.setViewportSize({ width, height: 800 })
        await page.goto('/p/layout/settings/runners')
        await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
        const edits = page.getByRole('button', { name: /^Edit / })
        await expect(edits.first()).toBeVisible()
        expect(await edits.count()).toBeGreaterThanOrEqual(3)
        const card = page.locator('table').locator('xpath=..')
        expect(await card.evaluate(el => el.scrollWidth - el.clientWidth), `card overflow ${where}`).toBeLessThanOrEqual(1)
        // The card hides its overflow, so a scrolling pane must not squash it: that would cut rows and the pager off.
        expect(await card.evaluate(el => el.scrollHeight - el.clientHeight), `card cut off ${where}`).toBeLessThanOrEqual(1)
        const box = await card.boundingBox()
        for (const edit of await edits.all()) {
          const b = (await edit.boundingBox())!
          expect(b.x, `Edit left ${where}`).toBeGreaterThanOrEqual(box!.x - 1)
          expect(b.x + b.width, `Edit right ${where}`).toBeLessThanOrEqual(box!.x + box!.width + 1)
        }
        expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), `page overflow ${where}`).toBeLessThanOrEqual(2)
        // The settings pane scrolls on its own above 720 px; nothing in the table may stretch the page below it.
        if (width > 720) expect(await page.evaluate(() => document.documentElement.scrollHeight - document.documentElement.clientHeight), `page scrolls down ${where}`).toBeLessThanOrEqual(1)
        // Every sort stays reachable: the Sort select shows whenever the number headings are folded away.
        const sortSelect = page.getByLabel('Sort')
        const numbersShown = await page.locator('thead').getByRole('button', { name: 'Parallel', exact: true }).isVisible()
        if (numbersShown) await expect(sortSelect, `Sort select hidden ${where}`).toBeHidden()
        else await expect(sortSelect, `Sort select ${where}`).toBeVisible()
        // Sort headings stay on one line while the table shows them.
        if (width > 720) {
          const heights = await page.locator('thead th button').evaluateAll(bs => bs.filter(b => b.getClientRects().length > 0).map(b => b.getBoundingClientRect().height))
          expect(heights.length, `sort headings ${where}`).toBeGreaterThanOrEqual(3)
          expect(Math.max(...heights), `headings on one line ${where}`).toBeLessThanOrEqual(24)
        }

        await edits.first().click()
        const dialog = page.getByRole('dialog')
        await expect(dialog).toBeVisible()
        const d = await dialog.evaluate(el => {
          const { left, right, top, bottom } = el.getBoundingClientRect()
          return { left, right, top, bottom, w: window.innerWidth, h: window.innerHeight }
        })
        expect(d.left, `dialog left ${where}`).toBeGreaterThanOrEqual(0)
        expect(d.right, `dialog right ${where}`).toBeLessThanOrEqual(d.w)
        expect(d.top, `dialog top ${where}`).toBeGreaterThanOrEqual(0)
        expect(d.bottom, `dialog bottom ${where}`).toBeLessThanOrEqual(d.h)
        expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), `page overflow with dialog ${where}`).toBeLessThanOrEqual(2)
        await dialog.locator('div.overflow-auto').evaluate(el => { el.scrollTop = el.scrollHeight })
        const save = dialog.getByRole('button', { name: 'Save' })
        await expect(save).toBeInViewport()
        await page.keyboard.press('Escape')
        await expect(dialog).toBeHidden()
      }
    }
  })

  test('Projects toolbar keeps search and equal filters on one row at 896 and 1440', async ({ page }) => {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    await page.goto('/')
    const search = page.getByRole('searchbox', { name: 'Search projects' })
    await expect(search).toBeVisible()

    for (const width of [896, 1440]) {
      await page.setViewportSize({ width, height: 900 })
      const measured = await search.evaluate(input => {
        const box = (el: Element) => {
          const { x, y, width, height, right } = el.getBoundingClientRect()
          return { x, y, width, height, right }
        }
        const toolbar = input.parentElement!.parentElement!
        const selects = [...toolbar.querySelectorAll('select')].filter(s => s.checkVisibility())
        const items = selects.map(box)
        const style = getComputedStyle(selects[0])
        return {
          search: box(input), filters: items,
          paddingRight: parseFloat(style.paddingRight),
          toolbar: box(toolbar),
        }
      })
      expect(measured.filters, `Sort select hidden at ${width}px`).toHaveLength(2)
      expect(measured.filters.every(item => Math.abs(item.y - measured.search.y) <= 1), `filter row at ${width}px`).toBe(true)
      expect(Math.max(...measured.filters.map(item => item.width)) - Math.min(...measured.filters.map(item => item.width))).toBeLessThanOrEqual(1)
      expect(measured.search.width).toBeGreaterThan(measured.filters[0].width)
      expect(measured.filters[0].x).toBeGreaterThanOrEqual(measured.search.right + 8)
      expect(measured.toolbar.right - measured.filters[measured.filters.length - 1].right).toBeLessThanOrEqual(18)
      expect(measured.paddingRight).toBeGreaterThanOrEqual(24)
    }

    // Each sort heading's button fills its cell's content box, and the heading row stays on one line.
    for (const width of [896, 1440]) {
      await page.setViewportSize({ width, height: 900 })
      const heads = await page.locator('thead th').evaluateAll(ths => ths.map(th => {
        const button = th.querySelector('button')
        const style = getComputedStyle(th)
        const content = th.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight)
        return { y: th.getBoundingClientRect().y, button: button ? button.getBoundingClientRect().width : null, content, height: button?.getBoundingClientRect().height ?? 0 }
      }))
      const sortable = heads.filter(h => h.button !== null)
      expect(sortable, `sort headings at ${width}px`).toHaveLength(5)
      for (const h of sortable) expect(Math.abs(h.button! - h.content), `heading button fills its cell at ${width}px`).toBeLessThanOrEqual(1)
      expect(heads.every(h => Math.abs(h.y - heads[0].y) <= 1), `heading row at ${width}px`).toBe(true)
      expect(Math.max(...sortable.map(h => h.height)), `headings on one line at ${width}px`).toBeLessThanOrEqual(24)
    }

    await page.setViewportSize({ width: 680, height: 900 })
    const narrow = await search.evaluate(input => ({ search: input.getBoundingClientRect(), filter: document.querySelector('select[aria-label="Status"]')!.getBoundingClientRect() }))
    expect(narrow.filter.y).toBeGreaterThan(narrow.search.y)

    await page.setViewportSize({ width: 390, height: 844 })
    await expect(page.getByRole('combobox', { name: 'Sort' })).toBeVisible()
    await expect(page.locator('thead').first()).toBeHidden()

    await search.focus()
    await expect.poll(() => search.evaluate(input => getComputedStyle(input).outlineStyle)).toBe('solid')
    await expect.poll(() => search.evaluate(input => getComputedStyle(input).outlineWidth)).toBe('2px')
  })

  test('Projects: the Waiting for you panel stays inside the screen at 390, 896 and 1440 in both themes', async ({ page }) => {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    await page.goto('/')
    const button = page.getByRole('button', { name: /^Waiting for you/ })
    await expect(button).toBeVisible()
    for (const theme of ['light', 'dark']) {
      await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
      for (const width of [390, 896, 1440]) {
        await page.setViewportSize({ width, height: 844 })
        await button.click()
        const panel = page.getByRole('region', { name: 'Waiting for you' })
        await expect(panel).toBeVisible()
        const box = await panel.evaluate(el => {
          const r = el.getBoundingClientRect()
          return { left: r.left, right: r.right, bottom: r.bottom, width: innerWidth, height: innerHeight }
        })
        expect(box.left, `panel left at ${width}px in ${theme}`).toBeGreaterThanOrEqual(0)
        expect(box.right, `panel right at ${width}px in ${theme}`).toBeLessThanOrEqual(box.width)
        expect(box.bottom, `panel bottom at ${width}px in ${theme}`).toBeLessThanOrEqual(box.height)
        expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), `overflow at ${width}px in ${theme}`).toBeLessThanOrEqual(2)
        await page.keyboard.press('Escape')
        await expect(panel).toBeHidden()
      }
    }
  })

  test('Projects: the page numbers fit at 390, 896 and 1440 in both themes', async ({ page }) => {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    await page.route('**/api/projects', async route => {
      const real = (await (await route.fetch()).json()) as { slug: string; title: string }[]
      const many = Array.from({ length: 120 }, (_, i) => ({ ...real[i % real.length], slug: `p${i}`, title: `Project ${i}` }))
      await route.fulfill({ json: many })
    })
    await page.addInitScript(() => localStorage.setItem('tsumugi.projects.pageSize', '10'))
    await page.goto('/?page=6')
    const nav = page.getByRole('navigation', { name: 'Pages' })
    await expect(nav.getByRole('button', { name: '8' })).toBeVisible()
    for (const theme of ['light', 'dark']) {
      await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
      for (const width of [390, 896, 1440]) {
        await page.setViewportSize({ width, height: 844 })
        const box = await nav.evaluate(el => {
          const r = el.getBoundingClientRect()
          return { left: r.left, right: r.right, width: innerWidth, rows: new Set([...el.querySelectorAll("button")].map(c => Math.round(c.getBoundingClientRect().top))).size }
        })
        expect(box.left, `pager left at ${width}px in ${theme}`).toBeGreaterThanOrEqual(0)
        expect(box.right, `pager right at ${width}px in ${theme}`).toBeLessThanOrEqual(box.width)
        expect(box.rows, `pager on one row at ${width}px in ${theme}`).toBe(1)
        const spot = await nav.evaluate(el => {
          const bar = el.parentElement!.getBoundingClientRect()
          const r = el.getBoundingClientRect()
          const rows = el.parentElement!.querySelector('label')!.getBoundingClientRect()
          const range = el.parentElement!.querySelector('p')!.getBoundingClientRect()
          return { middle: r.left + r.width / 2 - (bar.left + bar.width / 2), rowsLeft: rows.left - bar.left, rangeRight: bar.right - range.right, rowsRight: rows.right, rangeLeft: range.left, left: r.left, right: r.right }
        })
        expect(Math.abs(spot.middle), `pages centred at ${width}px in ${theme}`).toBeLessThanOrEqual(2)
        expect(spot.rowsLeft, `Rows at the left at ${width}px in ${theme}`).toBeLessThanOrEqual(24)
        expect(spot.rangeRight, `range at the right at ${width}px in ${theme}`).toBeLessThanOrEqual(24)
        if (width > 720) {
          expect(spot.rowsRight, `Rows before the pages at ${width}px in ${theme}`).toBeLessThan(spot.left)
          expect(spot.right, `pages before the range at ${width}px in ${theme}`).toBeLessThan(spot.rangeLeft)
        }
        expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), `overflow at ${width}px in ${theme}`).toBeLessThanOrEqual(2)
      }
    }
  })

  test('Projects: with 100 waiting, the Waiting for you heading and column heads stay put while the rows scroll', async ({ page }) => {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    await page.route('**/api/projects', async route => {
      const [base] = (await (await route.fetch()).json()) as { progress: object }[]
      await route.fulfill({ json: Array.from({ length: 100 }, (_, i) => ({ ...base, id: `p${i}`, slug: `p${i}`, title: `Project ${i + 1}`, pending_proposals: i % 3, progress: { ...base.progress, needs_you: 100 - i } })) })
    })
    await page.goto('/')
    for (const width of [390, 1440]) {
      await page.setViewportSize({ width, height: 844 })
      await page.getByRole('button', { name: 'Waiting for you, 100 projects' }).click()
      const panel = page.getByRole('region', { name: 'Waiting for you' })
      await panel.getByRole('link', { name: 'Project 100', exact: true }).scrollIntoViewIfNeeded()
      const spots = await panel.evaluate(el => {
        const top = (q: Element) => q.getBoundingClientRect().top
        const box = el.getBoundingClientRect()
        const head = el.querySelector('h2')!, col = [...el.querySelectorAll('th')].find(t => t.textContent === 'Triage')!
        const last = [...el.querySelectorAll('a')].find(a => a.textContent === 'Project 100')!
        return { panelTop: box.top, panelBottom: box.bottom, height: innerHeight, head: top(head), col: top(col), colBottom: col.getBoundingClientRect().bottom, last: top(last) }
      })
      expect(spots.panelBottom, `panel bottom at ${width}px`).toBeLessThanOrEqual(spots.height)
      expect(spots.head, `heading stays at ${width}px`).toBeGreaterThanOrEqual(spots.panelTop)
      expect(spots.col, `column heads stay at ${width}px`).toBeGreaterThanOrEqual(spots.panelTop)
      expect(spots.last, `last row shows under the column heads at ${width}px`).toBeGreaterThanOrEqual(spots.colBottom)
      await page.keyboard.press('Escape')
    }
  })

  /** The Glossary tab's routes, mocked from layout-forms.json: one entry, a new form on it, an entry flag, a flagged proposal. */
  async function mockGlossaryTab(page: import('@playwright/test').Page) {
    const fixture = JSON.parse(readFileSync(join(tmpdir(), 'gt-e2e', 'layout-forms.json'), 'utf8'))
    const japanese = fixture.japanese as string
    const line = (id: number) => ({
      id, character_id: null, file_id: 1, file_path: 'scenario/first.ks', ordinal: id, line_type: 'narration', speaker_raw: null, speaker_en: null,
      last_stage: null, source: `${japanese}の儀式が始まった。`, translation: `The Hakarigoto ceremony began, line ${id}.`, status: 'accepted',
      qc_status: 'ok', qc_issues: [], flags: [], note: null, reasons: [], preview: { lines: ['x'], fits: true, chars_per_line: 46, lines_per_box: 3, longest_row: 1 },
    })
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    const base = '**/api/projects/layout'
    await page.route(`${base}/reference/state`, route => route.fulfill({
      json: { job: null, audit_job: null, tabs: { glossary: 3, characters: 0, style_guide: 0, audit: 0 }, accept_all: 1, reject_all: 1, declined: 0 },
    }))
    await page.route(`${base}/glossary`, route => route.request().method() === 'GET' ? route.fulfill({ json: [fixture.glossary] }) : route.continue())
    await page.route(`${base}/glossary/pending-forms`, route => route.fulfill({ json: fixture.pending_forms }))
    await page.route(`${base}/glossary/flags`, route => route.fulfill({ json: fixture.flagged.entry_flags }))
    await page.route(`${base}/proposals?*`, route => route.fulfill({ json: fixture.flagged.proposals }))
    await page.route(`${base}/audit`, route => route.fulfill({ json: { job: null, counts: { waiting: 0, accepted: 0, declined: 0, rejected: 0 }, items: [] } }))
    await page.route(`${base}/lines?*`, route => route.fulfill({ json: { total: 7, items: Array.from({ length: 5 }, (_, i) => line(i + 1)) } }))
    await page.route(`${base}/lines/*/detail`, route => route.fulfill({ json: { line: line(42), before: [], after: [], reasons: [], position: 0 } }))
    return fixture as { japanese: string; long_reason: string; long_note: string; judge_reason: string; long_hint: string }
  }

  test('Reference Glossary list and detail fit in both themes at 896 and 1440', async ({ page }) => {
    const { japanese, long_reason: longReason, long_note: longNote, judge_reason: judgeReason, long_hint: longHint } = await mockGlossaryTab(page)
    for (const theme of ['light', 'dark']) {
      for (const width of [896, 1440]) {
        await page.setViewportSize({ width, height: 900 })
        const visit = async (item: string) => {
          await page.goto(`/p/layout/reference?tab=glossary&item=${item}`)
          await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
          const detail = page.getByRole('region', { name: 'Glossary detail' })
          await expect(detail.locator('[lang="ja"]').first()).toBeVisible()
          return detail
        }
        const inside = (detail: import('@playwright/test').Locator, box: import('@playwright/test').Locator) =>
          Promise.all([detail.boundingBox(), box.boundingBox()]).then(([d, b]) => b!.x >= d!.x - 1 && b!.x + b!.width <= d!.x + d!.width + 1)
        const check = async (detail: import('@playwright/test').Locator, what: string) => {
          const label = `${what} at ${width}px in ${theme}`
          expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), `document overflow, ${label}`).toBeLessThanOrEqual(2)
          expect(await detail.evaluate((el) => el.scrollWidth - el.clientWidth), `detail overflow, ${label}`).toBeLessThanOrEqual(2)
          const headword = await detail.locator('[lang="ja"]').first().evaluate((el) => {
            const rect = el.getBoundingClientRect()
            const card = el.closest('section')!.getBoundingClientRect()
            return rect.left >= card.left && rect.right <= card.right + 1
          })
          expect(headword, `headword inside the card, ${label}`).toBe(true)
          // A 20-character name with no ・ has no break but "anywhere", so it may take two lines in the 288 px list;
          // what must hold is that the title and the pill stay inside the row and the pill label stays on one line.
          const row = await page.getByRole('region', { name: 'Glossary list' }).locator('[aria-current]').first().evaluate((el) => {
            const box = el.getBoundingClientRect()
            const titleEl = el.querySelector('.font-medium')!
            // The flex item clamps its own rect to the row, so measure the glyphs: a Range over the name, and the item's scroll width.
            const range = document.createRange()
            range.selectNodeContents(titleEl)
            const glyphs = range.getBoundingClientRect()
            const pill = el.querySelector('.rounded-full')
            return {
              titleInside: glyphs.left >= box.left && glyphs.right <= box.right + 1 && titleEl.scrollWidth <= titleEl.clientWidth + 1,
              pillLines: pill ? pill.getBoundingClientRect().height / parseFloat(getComputedStyle(pill).lineHeight) : 1,
              pillInside: !pill || pill.getBoundingClientRect().right <= box.right + 1,
            }
          })
          expect(row.titleInside, `list row title inside its row, ${label}`).toBe(true)
          expect(row.pillInside, `list row pill inside its row, ${label}`).toBe(true)
          expect(row.pillLines, `list row pill label on one line, ${label}`).toBeLessThan(1.5)
        }

        let detail = await visit('f92')
        const formBox = detail.locator('li', { hasText: 'When should this form be used?' })
        await expect(formBox).toBeVisible()
        expect(await inside(detail, formBox), `new form box inside the card at ${width}px in ${theme}`).toBe(true)
        await check(detail, 'new form')

        detail = await visit('x93')
        const flagBox = detail.getByText('Flagged by the judge').locator('xpath=..')
        await expect(flagBox.getByText(longReason)).toBeVisible()
        expect(await inside(detail, flagBox), `flag box inside the card at ${width}px in ${theme}`).toBe(true)
        await check(detail, 'entry flag')

        detail = await visit('p301')
        const band = detail.getByText('Flagged by the judge').locator('xpath=../..')
        await expect(band.getByText(longReason)).toBeVisible()
        await expect(detail.getByRole('button', { name: 'Show more' })).toBeVisible()
        expect(await inside(detail, band), `proposal band inside the card at ${width}px in ${theme}`).toBe(true)
        expect(await inside(detail, detail.getByRole('button', { name: 'Show more' })), `Show more inside the card at ${width}px in ${theme}`).toBe(true)
        await check(detail, 'flagged proposal')

        detail = await visit('e1')
        await check(detail, 'entry')
        await detail.getByRole('button', { name: 'Edit', exact: true }).click()
        for (const label of ['Japanese', 'English', 'Category', 'Kind', 'Note', 'Excluded phrases']) {
          const field = detail.locator('label', { hasText: new RegExp(`^${label}`) }).locator('input, select, textarea').first()
          await expect(field).toBeVisible()
          expect(await inside(detail, field), `${label} field inside the card at ${width}px in ${theme}`).toBe(true)
        }
        const formsCard = detail.getByRole('region', { name: `Forms for ${japanese}` })
        await expect(formsCard).toBeVisible()
        const whenNote = detail.getByLabel('When to use Hakarigoto ritual')
        await expect(whenNote).toHaveValue(longNote)
        const noteLayout = await whenNote.evaluate((field) => ({
          tag: field.tagName,
          lines: field.scrollHeight / parseFloat(getComputedStyle(field).lineHeight),
          overflow: field.scrollWidth - field.clientWidth,
        }))
        expect(noteLayout.tag).toBe('TEXTAREA')
        expect(noteLayout.lines, `when-note lines at ${width}px in ${theme}`).toBeGreaterThan(2)
        expect(noteLayout.overflow, `when-note overflow at ${width}px in ${theme}`).toBeLessThanOrEqual(2)
        expect(await formsCard.evaluate((card) => card.scrollWidth - card.clientWidth), `forms card overflow at ${width}px in ${theme}`).toBeLessThanOrEqual(2)
        for (const text of [judgeReason, `Hint: ${longHint}`]) {
          await expect(formsCard.getByText(text)).toBeVisible()
          expect(await formsCard.getByText(text).evaluate((el, regionRight) => el.getBoundingClientRect().right <= regionRight + 1, await formsCard.evaluate((card) => card.getBoundingClientRect().right)), `"${text.slice(0, 20)}" inside the forms card at ${width}px in ${theme}`).toBe(true)
        }
        expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), `document overflow in the editor at ${width}px in ${theme}`).toBeLessThanOrEqual(2)
        expect(await detail.evaluate((el) => el.scrollWidth - el.clientWidth), `detail overflow in the editor at ${width}px in ${theme}`).toBeLessThanOrEqual(2)
      }
    }
  })

  for (const theme of ['light', 'dark']) {
    test(`on a phone the Glossary list opens a detail with a back link in ${theme}`, async ({ page }) => {
      await mockGlossaryTab(page)
      await page.setViewportSize({ width: 390, height: 844 })
      await page.goto('/p/layout/reference?tab=glossary')
      await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
      const list = page.getByRole('region', { name: 'Glossary list' })
      const detail = page.getByRole('region', { name: 'Glossary detail' })
      const overflow = () => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
      await expect(list).toBeVisible()
      await expect(detail).toBeHidden()
      expect(await overflow(), 'overflow on the list').toBeLessThanOrEqual(2)
      await list.getByRole('button', { name: /Flagged|Proposed|New form/ }).first().click()
      await expect(detail).toBeVisible()
      await expect(list).toBeHidden()
      expect(await overflow(), 'overflow on the detail').toBeLessThanOrEqual(2)
      await detail.getByRole('button', { name: 'Back to list' }).click()
      await expect(list).toBeVisible()
      await expect(detail).toBeHidden()
      expect(new URL(page.url()).searchParams.has('item')).toBe(false)
      expect(await overflow(), 'overflow back on the list').toBeLessThanOrEqual(2)
    })
  }

  /** The Characters tab's routes, mocked: two waiting proposals, an unnamed tag, and four characters that stress the layout. */
  const LONG_NAME = '鷺澤有里咲'.repeat(4) // 20 characters, no ・
  const NO_LINES_ID = 4
  const characterFixture = () => {
    const character = (id: number, over: Record<string, unknown>) => ({
      id, name_jp: '', family_en: '', given_en: '', speaker_en: '', aliases: [] as string[], gender: '', notes: '', personality_prompt: '',
      name_en: '', vndb_char_id: null, user_edited_fields: [], auto_named: false, lines: 0, ...over,
    })
    const flagReason = '理由'.repeat(120)
    const proposal = (id: number, key: string, status: string, payload: object) => ({
      id, kind: 'character', key, status, note: null, created_at: '2026-12-05T00:00:00Z', decided_at: null,
      samples: [1, 2].map((n) => ({ line_id: 100 + n, file_path: 'scenario/first.ks', ordinal: n, source: `${key}の台詞、その${n}。`.repeat(3), translation: `Line ${n} of ${key}, long enough to wrap in the block.` })),
      payload: { name: '', is_new: false, style: '', held: { name_en: '', gender: '', notes: '' }, line_count: 12, sample_line_ids: [101, 102], ...payload },
    })
    const characters = [
      character(1, { name_jp: '常坂 一登', family_en: 'Tokisaka', given_en: 'Kazuto', name_en: 'Tokisaka Kazuto', lines: 1020, aliases: ['一登'], gender: 'male', vndb_char_id: 'c123', personality_prompt: 'Easygoing, jokes to cover nerves.', notes: 'Hides worry behind jokes. '.repeat(8) }),
      character(2, { name_jp: LONG_NAME, family_en: 'Sagisawa', given_en: 'Arisa', name_en: 'Sagisawa Arisa', lines: 300, aliases: ['ありさ'] }),
      character(3, { name_jp: '雨宮 夏樹', family_en: 'Amemiya', given_en: 'Natsuki', name_en: 'Amemiya Natsuki', lines: 48, aliases: ['夏樹', 'なっちゃん', 'なつき先輩', '雨宮さん', 'ナツキ君'] }),
      character(NO_LINES_ID, { name_jp: '名無しの猫', name_en: 'Nameless Cat', lines: 0 }),
      character(5, { name_jp: '常坂 二乃', family_en: 'Tokisaka', given_en: 'Nino', name_en: 'Tokisaka Nino', lines: 210, aliases: ['二乃'] }),
    ]
    const person = (id: number, source_term: string, target_term: string, over: Record<string, unknown>) => ({
      id, source_term, target_term, category: 'person', notes: '', kind: 'fixed', forms: [], note_count: 0, character_id: null,
      owner_ids: [] as number[], name_kind: 'name', name_part: null, mismatch: false, ...over,
    })
    // Character 1 holds every kind of row; 常坂 is shared with character 5; character 2 has a 20-character name row; one person has no owner.
    const glossary = [
      person(101, '一登', 'Ichito', { owner_ids: [1], character_id: 1, name_part: 'given', mismatch: true }),
      person(102, '常坂', 'Tokisaka', { owner_ids: [1, 5], name_part: 'family' }),
      person(103, '一登くん', 'Kazuto-kun', { owner_ids: [1], character_id: 1, name_kind: 'address' }),
      person(104, 'かずっち', 'Kazu-chan', { owner_ids: [1], character_id: 1, name_kind: 'nickname', kind: 'flexible', forms: ['Kazzy', 'Kazu', 'Little Kazuto'].map((text, i) => ({
        id: 500 + i, text, when_note: 'Used by childhood friends when nobody else is listening, mostly while teasing him. '.repeat(3),
        status: i === 1 ? 'pending' : 'listed', origin: 'owner', line_id: null, reason: null, draft_note: null, created_at: '2026-12-05T00:00:00Z',
      })) }),
      person(105, LONG_NAME, 'Sagisawa' + 'Arisa'.repeat(8), { owner_ids: [2], character_id: 2, name_part: 'full' }),
      person(106, 'ユキ先輩', 'Yuki-senpai', { name_kind: 'nickname' }),
    ]
    const proposals = [
      proposal(1, '常坂 一登', 'pending', { name: '常坂 一登', style: 'Speaks in short, dry sentences and drops pronouns when teasing. '.repeat(3) }),
      proposal(2, '店長の娘さん', 'flagged', { name: "Manager's Daughter", is_new: true, style: 'Polite but quick to tease.', judged: { verdict: 'flag', reason: flagReason, runner: 'judge' } }),
    ]
    // A family name found in a full name: Accept renames 夏樹's character to 雨宮 夏樹.
    const familyName = {
      id: 3, kind: 'family_name', key: '雨宮夏樹', status: 'pending', note: null, created_at: '2026-12-09T00:00:00Z', decided_at: null, samples: [],
      payload: { character_id: 3, name_jp: '夏樹', family_jp: '雨宮', family_en: 'Amemiya'.repeat(4), line_count: 22, sample_line_ids: [] },
    }
    const speakers = [{ speaker: 'カフェの店長さん', lines: 214 }]
    const hits = [
      { id: 'v17', title: 'Hakarigoto no Yoru, the long title of a long novel '.repeat(2), alttitle: '秤事の夜、長い題名の長い物語'.repeat(2), released: '2020-05-29' },
      { id: 'v18', title: 'Short', alttitle: null, released: null },
    ]
    return { characters, proposals: [...proposals, familyName], speakers, glossary, hits, vndbId: 'v17' }
  }

  async function mockCharactersTab(page: import('@playwright/test').Page, data = characterFixture()) {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    const base = '**/api/projects/layout'
    const waiting = data.proposals.length + data.speakers.length
    const line = (id: number) => ({
      id, character_id: null, file_id: 1, file_path: 'scenario/first.ks', ordinal: id, line_type: 'dialogue', speaker_raw: null, speaker_en: null,
      last_stage: null, source: `その日の台詞、その${id}。`, translation: `The line said that day, number ${id}.`, status: 'accepted',
      qc_status: 'ok', qc_issues: [], flags: [], note: null, reasons: [], preview: { lines: ['x'], fits: true, chars_per_line: 46, lines_per_box: 3, longest_row: 1 },
    })
    await page.route(`${base}/reference/state`, route => route.fulfill({
      json: { job: null, audit_job: null, tabs: { glossary: 0, characters: waiting, style_guide: 0, audit: 0 }, accept_all: 0, reject_all: 0, declined: 0 },
    }))
    await page.route(base, async route => {
      if (route.request().method() !== 'GET') return route.continue()
      const response = await route.fetch()
      await route.fulfill({ response, json: { ...(await response.json()), vndb_id: data.vndbId } })
    })
    await page.route(`${base}/characters`, route => route.request().method() === 'GET' ? route.fulfill({ json: data.characters }) : route.continue())
    await page.route(`${base}/speakers`, route => route.fulfill({ json: data.speakers }))
    await page.route(`${base}/glossary`, route => route.request().method() === 'GET' ? route.fulfill({ json: data.glossary }) : route.continue())
    await page.route(`${base}/proposals?*`, route => route.fulfill({
      json: {
        job: null, counts: { pending: 1, flagged: 1, accepted: 0, rejected: 0 }, pending_by_kind: { glossary: 0, character: 1, style_guide: 0 },
        flagged_by_kind: { glossary: 0, character: 1, style_guide: 0 }, total: data.proposals.length, items: data.proposals,
      },
    }))
    await page.route(`${base}/lines?*`, route => {
      const params = new URL(route.request().url()).searchParams
      if (params.get('character_id') === String(NO_LINES_ID)) return route.fulfill({ json: { total: 0, items: [] } })
      return route.fulfill({ json: { total: 7, items: Array.from({ length: 5 }, (_, i) => line(i + 1)) } })
    })
    await page.route(`${base}/lines/*/detail`, route => route.fulfill({ json: { line: line(42), before: [], after: [], reasons: [], position: 0 } }))
    await page.route(`${base}/vndb/search?*`, route => route.fulfill({ json: data.hits }))
    return data
  }

  type PwPage = import('@playwright/test').Page
  type PwLocator = import('@playwright/test').Locator
  const setTheme = (page: PwPage, theme: string) => page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
  const pageOverflow = (page: PwPage) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  const insideBox = (outer: PwLocator, box: PwLocator) =>
    Promise.all([outer.boundingBox(), box.boundingBox()]).then(([o, b]) => b!.x >= o!.x - 1 && b!.x + b!.width <= o!.x + o!.width + 1)
  /** The x of each field's left edge, so the number of distinct values is the number of columns the form grid has. */
  const formColumns = (detail: PwLocator) => detail.evaluate((card) => {
    const labels = ['Japanese name', 'Family name', 'Given name', 'Name box', 'Gender']
    const fields = labels.map((text) => [...card.querySelectorAll('label')].find((l) => l.firstChild?.textContent?.trim() === text)!.querySelector('input, select')!)
    fields.push(card.querySelector('input[aria-label="Add a speaker tag"]')!)
    return new Set(fields.map((f) => Math.round(f.getBoundingClientRect().left))).size
  })

  test('the Patch page fits in every state', async ({ page }) => {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    const longPath = `D:\\games\\${'x'.repeat(81)}` // 90 characters, no spaces
    const current = {
      total: 36400, errors: 0, error_lines: [] as { id: number; file: string; label: string }[],
      ships: { english: 36365, accepted: 36000, approved: 200, edited: 100, triage: 40, drafted: 25, errors: 0, untranslated: 35 },
      build: { state: 'current', installable: true, built_at: '2026-12-23T21:40:00Z', changed_lines: 0, file: 'D:\\workspace\\layout\\build\\patch.xp3', errors_left_out: 3, font_lowered: 2 },
      install: { state: 'installed', name: 'patch.xp3', removable: true, folder: 'E:\\games\\ハッピーウィークエンド_Ver101', exe: 'E:\\games\\game.exe' },
    }
    const withErrors = {
      ...current, errors: 25,
      ships: { ...current.ships, english: 36340, accepted: 35975, errors: 25 },
      error_lines: Array.from({ length: 20 }, (_, i) => ({ id: 1000 + i, file: longPath, label: 'Encoding error: characters Shift-JIS cannot store' })),
      build: { ...current.build, state: 'stale', changed_lines: 41, file: longPath },
    }
    const output = [...Array.from({ length: 39 }, (_, i) => `line ${i + 1} of the tool output`), `C:\\${'y'.repeat(197)}`].join('\n')
    // a failed tool leaves no patch: the server removed the old one before it ran
    const afterFailure = {
      ...current,
      build: { state: 'not_built', installable: false, built_at: null, changed_lines: 0, file: null, errors_left_out: null, font_lowered: null },
    }
    let readiness: object = current
    await page.route('**/api/projects/layout/patch/readiness', route => route.fulfill({ json: readiness }))
    await page.route('**/api/projects/layout/patch/build', route => {
      readiness = afterFailure
      return route.fulfill({ status: 424, json: { detail: `Xp3Pack.exe failed: ${output}` } })
    })

    const patch = page.locator('section[aria-labelledby="patch-build"]')
    const game = page.locator('section[aria-labelledby="patch-game"]')
    // main scrolls the page, and a grid card lets long text bleed over its neighbour, so neither shows as page overflow
    const spill = (box: PwLocator) => box.evaluate(el => el.scrollWidth - el.clientWidth)
    const check = async (width: number, where: string) => {
      expect(await pageOverflow(page), `page overflow, ${where}`).toBeLessThanOrEqual(2)
      expect(await spill(page.locator('main')), `main overflow, ${where}`).toBeLessThanOrEqual(2)
      for (const card of await page.locator('main section').all()) {
        expect(await spill(card), `card overflow, ${where}`).toBeLessThanOrEqual(2)
        for (const button of await card.getByRole('button').all()) {
          expect(await insideBox(card, button), `button inside its card, ${where}`).toBe(true)
        }
      }
      const [a, b] = [(await patch.boundingBox())!, (await game.boundingBox())!]
      if (width === 390) expect(b.y, `cards stacked, ${where}`).toBeGreaterThanOrEqual(a.y + a.height)
      else {
        expect(b.x, `cards side by side, ${where}`).toBeGreaterThanOrEqual(a.x + a.width)
        expect(Math.abs(b.y - a.y), `cards level, ${where}`).toBeLessThanOrEqual(1)
        expect(Math.abs(b.height - a.height), `equal card heights, ${where}`).toBeLessThanOrEqual(1)
      }
    }

    for (const theme of ['light', 'dark']) {
      for (const width of [390, 896, 1440]) {
        await page.setViewportSize({ width, height: 900 })
        const open = async (state: object) => {
          readiness = state
          await page.goto('/p/layout/patch')
          await setTheme(page, theme)
          await expect(patch).toBeVisible()
        }
        const at = `at ${width}px in ${theme}`

        await open(current)
        await check(width, `installed and current ${at}`)

        await open(withErrors)
        await expect(page.getByRole('region', { name: 'QC errors' }).getByRole('listitem')).toHaveCount(20)
        await check(width, `error lines ${at}`)

        await open(current)
        await patch.getByRole('button', { name: 'Build', exact: true }).click()
        await expect(patch.getByText('File', { exact: true })).toHaveCount(0) // the box takes the rows' place
        await expect(game.getByRole('button', { name: 'Install', exact: true })).toBeDisabled()
        await patch.getByText('Show output').click()
        const shown = patch.locator('details > div')
        await expect(shown).toBeVisible()
        await check(width, `failed build ${at}`)
        expect(await spill(shown), `output wraps, failed build ${at}`).toBeLessThanOrEqual(2)
      }
    }
  })

  test('Reference Characters name popup fits', async ({ page }) => {
    await mockCharactersTab(page)
    await page.route('**/api/projects/layout/glossary/104/notes', route => route.fulfill({ json: [] }))
    for (const theme of ['light', 'dark']) {
      for (const width of [390, 896, 1440]) {
        await page.setViewportSize({ width, height: 800 })
        await page.goto('/p/layout/reference?tab=characters&item=c1')
        await setTheme(page, theme)
        const detail = page.getByRole('region', { name: 'Characters detail' })
        const check = async (opener: PwLocator, saveName: string, what: string) => {
          const where = `${what} at ${width}px in ${theme}`
          await opener.click()
          const dialog = page.getByRole('dialog')
          await expect(dialog).toBeVisible()
          if (what === 'edit popup') await expect(dialog.getByLabel('When to use Little Kazuto')).toBeVisible()
          const box = (await dialog.boundingBox())!
          const gaps = [box.x, box.y, width - box.x - box.width, 800 - box.y - box.height]
          for (const [i, side] of ['left', 'top', 'right', 'bottom'].entries()) {
            expect(gaps[i], `dialog ${side}, ${where}`).toBeGreaterThanOrEqual(-1)
            if (width === 390) expect(gaps[i], `dialog fills the phone at the ${side}, ${where}`).toBeLessThanOrEqual(1)
          }
          expect(await pageOverflow(page), `page overflow, ${where}`).toBeLessThanOrEqual(2)
          const body = dialog.locator('div.overflow-auto')
          expect(await body.evaluate(el => el.scrollWidth - el.clientWidth), `dialog body overflow, ${where}`).toBeLessThanOrEqual(2)
          // A when-note squeezed beside its form's name and buttons overflows nothing, so check its width.
          for (const note of await dialog.getByRole('textbox', { name: /^When to use/ }).all()) {
            expect((await note.boundingBox())!.width, `when-note width, ${where}`).toBeGreaterThanOrEqual(200)
          }
          // The footer check below means something only while the body is taller than its room.
          if (what === 'edit popup') expect(await body.evaluate(el => el.scrollHeight - el.clientHeight), `dialog body scrolls, ${where}`).toBeGreaterThan(0)
          await expect(dialog.getByRole('button', { name: saveName, exact: true }), `save button, ${where}`).toBeInViewport({ ratio: 1 })
          await page.keyboard.press('Escape')
          await expect(dialog).toBeHidden()
        }
        await check(detail.getByRole('button', { name: 'Add name' }), 'Add name', 'add popup')
        await check(detail.getByRole('listitem').filter({ hasText: 'かずっち' }).getByRole('button', { name: 'Edit', exact: true }), 'Save', 'edit popup')
      }
    }
  })

  test('the code of every page is asked for with the app, not after the session has answered', async ({ page }) => {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    for (const { path: address, name } of PAGES) {
      await page.goto(address)
      await expect(page.locator('h1').first()).toBeVisible()
      const late = await page.evaluate(() => {
        const files = performance.getEntriesByType('resource') as PerformanceResourceTiming[]
        const session = files.find(file => file.name.endsWith('/api/session'))!
        return files.filter(file => /\/assets\/.*\.js$/.test(file.name) && file.startTime > session.responseEnd).map(file => file.name)
      })
      expect(late, `${name}: its address belongs in its lazyPage call`).toEqual([])
    }
  })

  test('Projects shows as soon as its code is there, also when that comes after the session', async ({ page }) => {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    await page.route(/\/assets\/ProjectsPage-.*\.js$/, async route => { await new Promise(done => setTimeout(done, 60)); await route.continue() })
    await page.addInitScript(() => {
      new MutationObserver((_, seen) => { if (document.querySelector('h1')) { performance.mark('page shown'); seen.disconnect() } }).observe(document, { childList: true, subtree: true })
    })
    const waits: number[] = []
    for (let load = 0; load < 4; load++) {
      await page.goto('/')
      await expect(page.locator('h1').first()).toBeVisible()
      waits.push(await page.evaluate(() => {
        const code = (performance.getEntriesByType('resource') as PerformanceResourceTiming[]).find(file => file.name.includes('/assets/ProjectsPage-'))!
        return performance.getEntriesByName('page shown')[0].startTime - code.responseEnd
      }))
    }
    expect(Math.min(...waits), 'React holds a page back up to 300 ms after a placeholder').toBeLessThan(150) // the quickest of four, so a busy machine does not fail it
  })

  test('Reference Characters list and detail fit in both themes at 896 and 1440', async ({ page }) => {
    await mockCharactersTab(page)
    for (const theme of ['light', 'dark']) {
      for (const width of [896, 1440]) {
        await page.setViewportSize({ width, height: 900 })
        const visit = async (item: string) => {
          await page.goto(`/p/layout/reference?tab=characters&item=${encodeURIComponent(item)}`)
          await setTheme(page, theme)
          const detail = page.getByRole('region', { name: 'Characters detail' })
          await expect(detail.locator('[lang="ja"]').first()).toBeVisible()
          await expect(page.getByRole('region', { name: 'Characters list' }).locator('li > button').first()).toBeVisible()
          return detail
        }
        const check = async (detail: PwLocator, what: string) => {
          const label = `${what} at ${width}px in ${theme}`
          expect(await pageOverflow(page), `document overflow, ${label}`).toBeLessThanOrEqual(2)
          expect(await detail.evaluate((el) => el.scrollWidth - el.clientWidth), `detail overflow, ${label}`).toBeLessThanOrEqual(2)
          const headword = await detail.locator('[lang="ja"]').first().evaluate((el) => {
            const rect = el.getBoundingClientRect()
            const card = el.closest('section')!.getBoundingClientRect()
            return rect.left >= card.left && rect.right <= card.right + 1
          })
          expect(headword, `headword inside the card, ${label}`).toBe(true)
          // Every row: the title's glyphs (a Range, because the flex item clamps its own rect), the pill and the line count stay inside the row, each label on one line.
          const rows = await page.getByRole('region', { name: 'Characters list' }).locator('li > button').evaluateAll((buttons) => buttons.map((el) => {
            const box = el.getBoundingClientRect()
            const titleEl = el.querySelector('.font-medium')!
            const range = document.createRange()
            range.selectNodeContents(titleEl)
            const glyphs = range.getBoundingClientRect()
            const oneLine = (node: Element | null) => !node || node.getBoundingClientRect().height / parseFloat(getComputedStyle(node).lineHeight) < 1.5
            const inRow = (node: Element | null) => !node || node.getBoundingClientRect().right <= box.right + 1
            const pill = el.querySelector('.rounded-full')
            const count = [...el.querySelectorAll('.shrink-0 > .text-meta')][0] ?? null
            return {
              title: titleEl.textContent,
              titleInside: glyphs.left >= box.left && glyphs.right <= box.right + 1 && titleEl.scrollWidth <= titleEl.clientWidth + 1,
              pillOk: oneLine(pill) && inRow(pill),
              countOk: oneLine(count) && inRow(count),
            }
          }))
          expect(rows.length, `rows listed, ${label}`).toBeGreaterThanOrEqual(7)
          for (const row of rows) {
            expect(row.titleInside, `row title "${row.title}" inside its row, ${label}`).toBe(true)
            expect(row.pillOk, `row pill on one line inside "${row.title}", ${label}`).toBe(true)
            expect(row.countOk, `row line count on one line inside "${row.title}", ${label}`).toBe(true)
          }
        }
        const strip = (detail: PwLocator) => detail.locator('dl.border-y')

        // A character with a waiting style: the facts strip, the speaking style and the ochre style block.
        let detail = await visit('c1')
        const styleBlock = detail.locator('.border-need-line')
        await expect(styleBlock.getByRole('button', { name: 'Accept', exact: true })).toBeVisible()
        expect(await insideBox(detail, strip(detail)), `facts strip inside the card, ${width}px ${theme}`).toBe(true)
        expect(await insideBox(detail, styleBlock), `style block inside the card, ${width}px ${theme}`).toBe(true)
        expect(await insideBox(styleBlock, styleBlock.getByRole('button', { name: 'Reject' })), `Reject inside the style block, ${width}px ${theme}`).toBe(true)
        await check(detail, 'character with a style proposal')

        // Five aliases: six chips wrap inside the strip.
        detail = await visit('c3')
        const chips = strip(detail).getByTestId('tag-chip')
        expect(await chips.count()).toBe(6)
        for (let i = 0; i < 6; i++) expect(await insideBox(strip(detail), chips.nth(i)), `tag chip ${i} inside the strip, ${width}px ${theme}`).toBe(true)
        expect(await insideBox(detail, strip(detail)), `facts strip inside the card, ${width}px ${theme}`).toBe(true)
        await check(detail, 'character with five aliases')

        // The names section: Names, Address and Nicknames groups, a shared surname and a mismatch row, all inside the card.
        detail = await visit('c1')
        for (const group of ['Names', 'Address', 'Nicknames']) {
          const region = detail.getByRole('group', { name: group, exact: true })
          await expect(region).toBeVisible()
          expect(await insideBox(detail, region), `${group} group inside the card, ${width}px ${theme}`).toBe(true)
        }
        await expect(detail.getByText('Shared')).toBeVisible()
        await expect(detail.getByText('Mismatch')).toBeVisible()
        await check(detail, 'character with name rows')

        detail = await visit('c2')
        const longRow = detail.getByRole('group', { name: 'Names', exact: true })
        await expect(longRow).toBeVisible()
        expect(await insideBox(detail, longRow), `a long name row inside the card, ${width}px ${theme}`).toBe(true)
        await check(detail, 'character with a 20-character name')

        detail = await visit('e106')
        await expect(detail.getByLabel('Belongs to')).toBeVisible()
        await check(detail, 'person without a character')

        detail = await visit(`c${NO_LINES_ID}`)
        await expect(detail.getByText('0 lines')).toBeVisible()
        await check(detail, 'character with no lines')

        detail = await visit('p2')
        const flag = detail.getByText('Flagged by the judge')
        await expect(flag).toBeVisible()
        expect(await insideBox(detail, flag), `flag line inside the card, ${width}px ${theme}`).toBe(true)
        await check(detail, 'flagged new character')

        detail = await visit('n3')
        await expect(detail.getByLabel('Family name')).toBeVisible()
        await expect(detail.getByRole('button', { name: 'Accept' })).toBeVisible()
        expect(await insideBox(detail, strip(detail)), `facts strip inside the card, ${width}px ${theme}`).toBe(true)
        expect(await insideBox(detail, detail.getByLabel('Family name')), `family name field inside the card, ${width}px ${theme}`).toBe(true)
        await check(detail, 'family name proposal')

        detail = await visit('tカフェの店長さん')
        await expect(detail.getByText('214 lines')).toBeVisible()
        expect(await insideBox(detail, strip(detail)), `facts strip inside the card, ${width}px ${theme}`).toBe(true)
        await check(detail, 'unnamed speaker tag')
      }
    }
  })

  test('Reference Characters form fits at 896 and 1440', async ({ page }) => {
    await mockCharactersTab(page)
    for (const [width, columns] of [[896, 2], [1440, 3]]) {
      await page.setViewportSize({ width, height: 900 })
      await page.goto('/p/layout/reference?tab=characters&item=c2')
      const detail = page.getByRole('region', { name: 'Characters detail' })
      await detail.getByRole('button', { name: 'Edit', exact: true }).first().click()
      await expect(detail.getByRole('button', { name: 'Save' })).toBeVisible()
      expect(await formColumns(detail), `form columns at ${width}px`).toBe(columns)
      for (const field of [detail.getByLabel('Japanese name'), detail.getByLabel('Family name'), detail.getByLabel('Given name'), detail.getByLabel('Name box'), detail.getByLabel('Gender'), detail.getByLabel('Add a speaker tag'), detail.getByLabel('Speaking style'), detail.getByLabel('Notes')]) {
        expect(await insideBox(detail, field), `a form field inside the card at ${width}px`).toBe(true)
      }
      const headword = await detail.locator('h2 [lang="ja"]').first().evaluate((el) => {
        const rect = el.getBoundingClientRect()
        const card = el.closest('section')!.getBoundingClientRect()
        return rect.left >= card.left && rect.right <= card.right + 1
      })
      expect(headword, `form heading inside the card at ${width}px`).toBe(true)
      expect(await detail.evaluate((el) => el.scrollWidth - el.clientWidth), `form overflow at ${width}px`).toBeLessThanOrEqual(2)
      expect(await pageOverflow(page), `document overflow in the form at ${width}px`).toBeLessThanOrEqual(2)

      // Save on a rename lists the rows to update; a long row and a shared surname stay inside the card.
      await page.route('**/api/projects/layout/characters/2/rename-preview', route => route.fulfill({
        json: [
          { entry_id: 105, source_term: LONG_NAME, old: 'Sagisawa' + 'Arisa'.repeat(8), new: 'Sagisawa' + 'Alisa'.repeat(8), owners: 1, ticked: true },
          { entry_id: 102, source_term: '常坂', old: 'Tokisaka', new: 'Tokizaka', owners: 2, ticked: false },
        ],
      }))
      await detail.getByLabel('Given name').fill('Alisa')
      await detail.getByRole('button', { name: 'Save' }).click()
      const list = detail.getByRole('group', { name: 'Also update these names' })
      await expect(list).toBeVisible()
      expect(await insideBox(detail, list), `update list inside the card at ${width}px`).toBe(true)
      expect(await detail.evaluate((el) => el.scrollWidth - el.clientWidth), `update list overflow at ${width}px`).toBeLessThanOrEqual(2)
      expect(await pageOverflow(page), `document overflow in the update list at ${width}px`).toBeLessThanOrEqual(2)
      await page.unroute('**/api/projects/layout/characters/2/rename-preview')
    }
  })

  test('Reference Characters empty state fits', async ({ page }) => {
    const data = characterFixture()
    await mockCharactersTab(page, { ...data, characters: [], proposals: [], speakers: [] })
    for (const width of [390, 1440]) for (const theme of ['light', 'dark']) {
      await page.setViewportSize({ width, height: 900 })
      await page.goto('/p/layout/reference?tab=characters')
      await setTheme(page, theme)
      const detail = page.getByRole('region', { name: 'Characters detail' })
      await expect(detail.getByRole('heading', { name: 'No characters yet' })).toBeVisible()
      for (const name of ['Import from VNDB', 'Add character']) {
        expect(await insideBox(detail, detail.getByRole('button', { name })), `${name} inside the card at ${width}px in ${theme}`).toBe(true)
      }
      expect(await pageOverflow(page), `document overflow in the empty state at ${width}px in ${theme}`).toBeLessThanOrEqual(2)
    }
  })

  test('the VNDB import popup fits in both steps', async ({ page }) => {
    await mockCharactersTab(page)
    await page.route('**/api/projects/layout/vndb/import', route => route.fulfill({
      json: { vndb_id: 'v17', added: 128, updated: 14, linked: 2, skipped: 3, ambiguous_keys: 4, lines_resolved: 113664 },
    }))
    for (const width of [390, 896, 1440]) for (const theme of ['light', 'dark']) {
      const at = `at ${width}px in ${theme}`
      await page.setViewportSize({ width, height: 844 })
      await page.goto('/p/layout/reference?tab=characters')
      await setTheme(page, theme)
      await expect(page.getByRole('link', { name: 'VNDB v17' })).toBeVisible() // the popup searches on opening only for a game it knows by then
      await page.getByRole('region', { name: 'Characters list' }).getByRole('button', { name: 'Import from VNDB' }).click()
      const dialog = page.getByRole('dialog', { name: 'Import from VNDB' })
      await expect(dialog.getByRole('radio')).toHaveCount(2)
      const rows = dialog.getByRole('listitem')
      for (const target of [rows.nth(0), rows.nth(1), rows.nth(0).getByRole('link')]) {
        expect(await insideBox(dialog, target), `result inside the popup ${at}`).toBe(true)
      }
      // A click on the row, away from its text, picks it; the link is not covered by that.
      await rows.nth(1).click({ position: { x: 4, y: 4 } })
      await expect(dialog.getByRole('radio').nth(1)).toBeChecked()
      await rows.nth(1).getByRole('link').click({ trial: true })
      expect(await dialog.evaluate((el) => el.scrollWidth - el.clientWidth), `popup overflow ${at}`).toBeLessThanOrEqual(2)
      await dialog.getByRole('button', { name: 'Import characters' }).click()
      const cells = dialog.getByRole('status').getByRole('listitem')
      await expect(cells).toHaveCount(5)
      await expect(dialog.getByRole('button', { name: 'Done' })).toBeFocused()
      for (let n = 0; n < 5; n++) expect(await insideBox(dialog, cells.nth(n)), `figure ${n} inside the popup ${at}`).toBe(true)
      expect(await dialog.evaluate((el) => el.scrollWidth - el.clientWidth), `result overflow ${at}`).toBeLessThanOrEqual(2)
      expect(await pageOverflow(page), `document overflow ${at}`).toBeLessThanOrEqual(2)
    }
  })

  test('on a phone the Characters list opens a detail with a back link', async ({ page }) => {
    await mockCharactersTab(page)
    await page.setViewportSize({ width: 390, height: 844 })
    await page.goto('/p/layout/reference?tab=characters')
    const list = page.getByRole('region', { name: 'Characters list' })
    const detail = page.getByRole('region', { name: 'Characters detail' })
    await expect(list).toBeVisible()
    await expect(detail).toBeHidden()
    expect(await pageOverflow(page), 'overflow on the list').toBeLessThanOrEqual(2)
    await list.getByRole('button', { name: /カフェの店長さん/ }).click()
    await expect(detail).toBeVisible()
    await expect(list).toBeHidden()
    expect(await pageOverflow(page), 'overflow on the detail').toBeLessThanOrEqual(2)
    await detail.getByRole('button', { name: 'Back to list' }).click()
    await expect(list).toBeVisible()
    await expect(detail).toBeHidden()
    expect(new URL(page.url()).searchParams.has('item')).toBe(false)
    expect(await pageOverflow(page), 'overflow back on the list').toBeLessThanOrEqual(2)
    // The form is one column.
    await list.getByRole('button', { name: new RegExp(LONG_NAME) }).click()
    await detail.getByRole('button', { name: 'Edit', exact: true }).first().click()
    await expect(detail.getByRole('button', { name: 'Save' })).toBeVisible()
    expect(await formColumns(detail), 'form columns on a phone').toBe(1)
    expect(await pageOverflow(page), 'overflow in the form').toBeLessThanOrEqual(2)
    expect(await insideBox(detail, detail.getByLabel('Given name')), 'a form field inside the card on a phone').toBe(true)
  })

  /** The Style guide tab's reads, mocked: a guide of about 9,000 characters, four History entries and one waiting addition. */
  const guideFixture = () => {
    const rules = Array.from({ length: 78 }, (_, i) => `- Rule ${i + 1}: keep the speaker's register and never invent a name for a minor character.`)
    const style_guide = [
      'Project rules',
      ...rules,
      '- Keep the example 「先輩、また明日ね」 as "See you tomorrow, senior." and 先輩 as senior throughout.',
    ].join('\n\n')
    const rule = (text: string) => `- ${text}`
    const items = [
      { type: 'version', id: 4, event: 'restore', label: '', who: 'you', at: '2026-12-05T09:00:00Z', added: [rule('Keep 先輩 as senior throughout.')], removed: [], current: true, restored_from_at: '2026-12-03T10:00:00Z' },
      { type: 'version', id: 3, event: 'edit', label: 'Edited by you', who: 'you', at: '2026-12-04T09:00:00Z', added: [rule('Narration stays in the present tense, as the base guide says, except inside a memory the speaker is telling.'), rule('Keep 先輩 as senior.')], removed: [rule('Narration is past tense.')], current: false, restored_from_at: null },
      { type: 'rejected', proposal_id: 7, label: 'Addition rejected', who: 'you', at: '2026-12-03T09:00:00Z', rules: [rule('Never use contractions in narration.')] },
      { type: 'version', id: 1, event: 'seed', label: 'Saved before History', who: null, at: '2026-12-01T09:00:00Z', added: [], removed: [], current: false, restored_from_at: null },
    ]
    const addition = {
      id: 9, kind: 'style_guide', key: 'style', status: 'pending', created_at: '2026-12-05T00:00:00Z', decided_at: null,
      note: 'Three scenes address the heroine as 先輩 and the draft shifted between senior and sempai; one rule would settle it.',
      payload: { rules: [rule('Address the heroine as "senior" in every scene, even when the Japanese drops 先輩 for her name, to keep the line consistent across the whole game.')], sample_line_ids: [101, 102] },
      samples: [1, 2].map((n) => ({ line_id: 100 + n, file_path: 'scenario/first.ks', ordinal: n, source: `先輩、その${n}。`, translation: `Senior, number ${n}.` })),
    }
    const context = {
      id: 10, kind: 'context', key: 'context', status: 'pending', created_at: '2026-12-05T00:00:00Z', decided_at: null, note: null,
      payload: {
        replaces: 'A romance game about a student who moves to a seaside town and meets three heroines, each with a secret she keeps from the others until the festival at the end of summer.',
        text: 'The player is a student who moves to a seaside town and meets three heroines, each with a secret she keeps from the others until the festival at the end of summer. ' + 'Narration is in the first person.'.repeat(3),
        sample_line_ids: [101, 102],
      },
    }
    return { style_guide, cut: 10500, items, addition, context }
  }

  async function mockStyleGuideTab(page: PwPage, data = guideFixture()) {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    const base = '**/api/projects/layout'
    await page.route(`${base}/reference/state`, route => route.fulfill({
      json: { job: null, audit_job: null, tabs: { glossary: 0, characters: 0, style_guide: 1, audit: 0 }, accept_all: 0, reject_all: 0, declined: 0 },
    }))
    await page.route(`${base}/style-guide/history`, route => route.fulfill({ json: { style_guide: data.style_guide, cut: data.cut, items: data.items } }))
    await page.route(`${base}/proposals?*`, route => {
      const items = new URL(route.request().url()).searchParams.get('kind') === 'context' ? [data.context] : [data.addition]
      return route.fulfill({
        json: {
          job: null, counts: { pending: 1, flagged: 0, accepted: 0, rejected: 0 }, pending_by_kind: { glossary: 0, character: 0, style_guide: 1, context: 0 },
          flagged_by_kind: { glossary: 0, character: 0, style_guide: 0, context: 0 }, total: 1, items,
        },
      })
    })
    return data
  }

  const guideTab = (page: PwPage) => ({
    guide: page.getByRole('region', { name: 'Style guide' }),
    history: page.getByRole('complementary', { name: 'History' }),
  })

  for (const theme of ['light', 'dark']) {
    test(`style guide: History sits beside the guide at 1440 and under it at 896, no sideways scroll, in ${theme}`, async ({ page }) => {
      await mockStyleGuideTab(page)
      for (const width of [896, 1440]) {
        await page.setViewportSize({ width, height: 900 })
        await page.goto('/p/layout/reference?tab=style-guide')
        await setTheme(page, theme)
        const { guide, history } = guideTab(page)
        await expect(history.getByRole('listitem')).toHaveCount(4)
        const label = `at ${width}px in ${theme}`
        const [text, aside, card] = await Promise.all([
          guide.locator('p.whitespace-pre-wrap').last().boundingBox(),
          history.boundingBox(),
          guide.boundingBox(),
        ])
        if (width === 1440) {
          expect(aside!.x, `History starts right of the guide text, ${label}`).toBeGreaterThanOrEqual(text!.x + text!.width)
          expect(aside!.y, `History is level with the top of the guide, ${label}`).toBeLessThan(card!.y + 100)
          expect(await history.evaluate((el) => getComputedStyle(el).position), `History sticks, ${label}`).toBe('sticky')
        } else {
          expect(aside!.y, `History sits under the guide text, ${label}`).toBeGreaterThanOrEqual(text!.y + text!.height)
          expect(await history.evaluate((el) => getComputedStyle(el).position), `History does not stick, ${label}`).toBe('static')
        }
        expect(aside!.x + aside!.width, `History inside the card, ${label}`).toBeLessThanOrEqual(card!.x + card!.width + 1)
        expect(await guide.evaluate((el) => el.scrollWidth - el.clientWidth), `guide card overflow, ${label}`).toBeLessThanOrEqual(2)
        expect(await pageOverflow(page), `document overflow, ${label}`).toBeLessThanOrEqual(2)
        expect(await page.evaluate(() => { const m = document.querySelector('main')!; return m.scrollHeight - m.clientHeight }), `the page frame does not scroll, ${label}`).toBeLessThanOrEqual(1)
      }
    })
  }

  test('style guide: an open History entry and the Edit text box (capped at 640 px) fit', async ({ page }) => {
    await mockStyleGuideTab(page)
    for (const width of [896, 1440]) {
      await page.setViewportSize({ width, height: 900 })
      await page.goto('/p/layout/reference?tab=style-guide')
      const { guide, history } = guideTab(page)
      await history.getByRole('button', { name: /Edited by you/ }).click()
      await expect(history.getByText('Keep 先輩 as senior.')).toBeVisible()
      for (const line of await history.locator('li p').all()) {
        expect(await insideBox(history, line), `an open History line inside History at ${width}px`).toBe(true)
      }
      expect(await guide.evaluate((el) => el.scrollWidth - el.clientWidth), `guide card overflow with an open entry at ${width}px`).toBeLessThanOrEqual(2)

      await guide.getByRole('button', { name: 'Edit', exact: true }).click()
      const box = guide.getByRole('textbox', { name: 'Style guide' })
      await expect(box).toBeVisible()
      const size = await box.evaluate((el) => ({ height: el.getBoundingClientRect().height, scroll: el.scrollHeight, client: el.clientHeight }))
      expect(size.height, `Edit box capped at 640 px at ${width}px`).toBeLessThanOrEqual(641)
      expect(size.height, `Edit box fills its cap at ${width}px`).toBeGreaterThanOrEqual(600)
      expect(size.scroll, `the 9,000-character guide scrolls inside the Edit box at ${width}px`).toBeGreaterThan(size.client)
      expect(await insideBox(guide, box), `Edit box inside the card at ${width}px`).toBe(true)
      expect(await insideBox(guide, guide.getByRole('button', { name: 'Save', exact: true })), `Save inside the card at ${width}px`).toBe(true)
      await expect(history.getByRole('button', { name: 'Restore', exact: true }).first()).toBeDisabled()
      expect(await pageOverflow(page), `document overflow in Edit at ${width}px`).toBeLessThanOrEqual(2)
    }
  })

  test('style guide: the waiting addition box fits at 896 and on a 390 px phone', async ({ page }) => {
    await mockStyleGuideTab(page)
    for (const width of [896, 390]) {
      await page.setViewportSize({ width, height: width === 390 ? 844 : 900 })
      await page.goto('/p/layout/reference?tab=style-guide')
      const { guide } = guideTab(page)
      const addition = guide.locator('div.border-need-line').nth(1) // the Context box is above it
      await expect(addition.getByRole('button', { name: 'Add to guide' })).toBeVisible()
      const fits = async (what: string) => {
        const box = await addition.boundingBox()
        const card = await guide.boundingBox()
        expect(box!.x + box!.width, `addition box inside the card, ${what} at ${width}px`).toBeLessThanOrEqual(card!.x + card!.width + 1)
        const outside = await addition.evaluate((el) => {
          const rect = el.getBoundingClientRect()
          return [...el.querySelectorAll('p, a, button, textarea')].filter((child) => {
            const r = child.getBoundingClientRect()
            return r.left < rect.left - 1 || r.right > rect.right + 1
          }).length
        })
        expect(outside, `addition children inside the box, ${what} at ${width}px`).toBe(0)
        expect(await pageOverflow(page), `document overflow, ${what} at ${width}px`).toBeLessThanOrEqual(2)
      }
      await expect(addition.getByText(/Reference's note/)).toBeVisible()
      await expect(addition.getByRole('link', { name: '#101' })).toBeVisible()
      for (const name of ['Add to guide', 'Edit, then add', 'Reject']) await expect(addition.getByRole('button', { name })).toBeVisible()
      await fits('waiting')
      await addition.getByRole('button', { name: 'Edit, then add' }).click()
      await expect(addition.getByRole('textbox', { name: 'Rule' })).toBeVisible()
      await fits('editing')
    }
  })

  for (const theme of ['light', 'dark']) {
    test(`style guide: the waiting Context box fits at 896, 1440 and on a 390 px phone in ${theme}`, async ({ page }) => {
      await mockStyleGuideTab(page)
      for (const width of [896, 1440, 390]) {
        await page.setViewportSize({ width, height: width === 390 ? 844 : 900 })
        await page.goto('/p/layout/reference?tab=style-guide')
        await setTheme(page, theme)
        const { guide } = guideTab(page)
        const box = guide.locator('div.border-need-line').first()
        await expect(box.getByRole('button', { name: 'Accept', exact: true })).toBeVisible()
        const fits = async (what: string) => {
          const rect = await box.boundingBox()
          const card = await guide.boundingBox()
          expect(rect!.x + rect!.width, `Context box inside the card, ${what} at ${width}px in ${theme}`).toBeLessThanOrEqual(card!.x + card!.width + 1)
          const outside = await box.evaluate((el) => {
            const r = el.getBoundingClientRect()
            return [...el.querySelectorAll('p, button, textarea')].filter((child) => {
              const c = child.getBoundingClientRect()
              return c.left < r.left - 1 || c.right > r.right + 1
            }).length
          })
          expect(outside, `Context children inside the box, ${what} at ${width}px in ${theme}`).toBe(0)
          expect(await guide.evaluate((el) => el.scrollWidth - el.clientWidth), `guide card overflow, ${what} at ${width}px in ${theme}`).toBeLessThanOrEqual(2)
          expect(await pageOverflow(page), `document overflow, ${what} at ${width}px in ${theme}`).toBeLessThanOrEqual(2)
        }
        for (const name of ['Accept', 'Edit then accept', 'Reject']) await expect(box.getByRole('button', { name, exact: true })).toBeVisible()
        await fits('waiting')
        await box.getByRole('button', { name: 'Edit then accept' }).click()
        await expect(box.getByRole('textbox', { name: 'Context' })).toBeVisible()
        await fits('editing')
      }
    })
  }

  /** The Audit tab's reads, mocked: one term each for waiting (with a Not found), flagged, accepted, edited, declined and rejected. */
  const AUDIT_IDS = { waiting: 1, flagged: 2, accepted: 3, edited: 4, declined: 5, rejected: 6 }
  const auditFixture = () => {
    const japanese = '秤事'.repeat(14)
    const longWord = 'Hakarigoto'.repeat(12)
    const longText = 'The audit saw this name rendered three ways, ' + 'and the model was unsure which one the story means. '.repeat(5)
    const group = (spelling: string, ids: number[]) => ({ spelling, spellings: [spelling], count: ids.length, line_ids: ids })
    const base = { category: 'concept', entry_note: '', kind: 'fixed', suggested: '', term_lines: 60, sample_line_ids: [] as number[] }
    const item = (id: number, key: string, status: string, note: string | null, payload: object) => ({
      id, kind: 'audit', key, status, note, samples: [], created_at: '2026-12-05T00:00:00Z', decided_at: null,
      payload: { ...base, english: '', decision: 'no_majority', groups: [], not_found: [], ...payload },
    })
    const items = [
      item(AUDIT_IDS.waiting, japanese, 'pending', null, {
        groups: [group(longWord, [123456789012, 1000, 1001]), group('Weighing', [201, 202]), group('Scales', [203]), group('Balance of ' + 'x'.repeat(40), [204, 205, 206])],
        not_found: [301, 302, 303],
      }),
      item(AUDIT_IDS.flagged, japanese + '二', 'flagged', null, {
        groups: [group('Weighing', [201, 202]), group('Scales', [203])],
        judged: { verdict: 'flag', reason: longText.slice(0, 300), gate: 'Two renderings tie.' },
      }),
      item(AUDIT_IDS.accepted, japanese + '三', 'accepted', null, {
        english: 'Weighing', kind: 'flexible', forms: ['Scales'], decision: 'majority', accepted_by: 'audit',
        groups: [group('Weighing', [201, 202]), group('Scales', [203])], live: { state: 'same', entry: { id: 5 } },
      }),
      item(AUDIT_IDS.edited, japanese + '四', 'accepted', null, {
        english: 'Weighing', kind: 'fixed', decision: 'majority', accepted_by: 'judge', groups: [group('Weighing', [201, 202])], live: { state: 'edited' },
      }),
      item(AUDIT_IDS.declined, japanese + '五', 'declined', longText.slice(0, 200), { decision: 'not_term', groups: [group('Weighing', [201])] }),
      item(AUDIT_IDS.rejected, japanese + '六', 'rejected', longText.slice(0, 200), { groups: [group('Weighing', [201]), group('Scales', [203])] }),
    ]
    return { japanese, items }
  }

  async function mockAuditTab(page: PwPage, data = auditFixture()) {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    const base = '**/api/projects/layout'
    await page.route(`${base}/reference/state`, route => route.fulfill({
      json: { job: null, audit_job: null, tabs: { glossary: 0, characters: 0, style_guide: 0, audit: 2 }, accept_all: 0, reject_all: 0, declined: 0 },
    }))
    await page.route(`${base}/audit`, route => route.fulfill({
      json: { job: null, counts: { waiting: 2, accepted: 2, declined: 1, rejected: 1 }, items: data.items },
    }))
    await page.route(`${base}/lines?*`, route => {
      const ids = (new URL(route.request().url()).searchParams.get('ids') ?? '').split(',').filter(Boolean).map(Number)
      const line = (id: number) => ({
        id, character_id: null, file_id: 1, file_path: 'scenario/first.ks', ordinal: id, line_type: 'narration', speaker_raw: null, speaker_en: null,
        last_stage: null, source: `${data.japanese}の儀式が始まった。`, translation: `The Weighing, Scales and Hakarigoto ceremony began, line ${id}.`,
        status: 'accepted', qc_status: 'ok', qc_issues: [], flags: [], note: null, reasons: [],
        preview: { lines: ['x'], fits: true, chars_per_line: 46, lines_per_box: 3, longest_row: 1 },
      })
      return route.fulfill({ json: { total: ids.length, items: ids.map(line) } })
    })
    return data
  }

  for (const theme of ['light', 'dark']) {
    test(`audit: each detail state fits at 896 and 1440 in ${theme}, with no sideways scroll`, async ({ page }) => {
      await mockAuditTab(page)
      for (const width of [896, 1440]) {
        await page.setViewportSize({ width, height: 900 })
        for (const [state, id] of Object.entries(AUDIT_IDS)) {
          const label = `${state} term at ${width}px in ${theme}`
          await page.goto(`/p/layout/reference?tab=audit&item=a${id}`)
          await setTheme(page, theme)
          const detail = page.getByRole('region', { name: 'Audit detail' })
          await expect(detail.locator('[lang="ja"]').first()).toBeVisible()
          await expect(detail.locator('li[data-row] [lang="ja"]').first()).toBeVisible() // an example line arrived
          if (state === 'waiting') {
            await expect(detail.locator('li[data-row]').filter({ hasText: 'Not found' })).toBeVisible()
            await expect(detail.getByRole('link', { name: '#123456789012' })).toBeVisible()
          }
          const fit = await detail.evaluate((el) => {
            const box = el.getBoundingClientRect()
            const outside = [...el.querySelectorAll('h2, h3, p, dd, a, button, label, input, [lang="ja"]')].filter((child) => {
              const rect = child.getBoundingClientRect()
              return rect.width > 0 && (rect.left < box.left - 1 || rect.right > box.right + 1)
            }).map((child) => child.textContent?.slice(0, 30))
            const wide = [...el.querySelectorAll('*')].filter((child) => child.getBoundingClientRect().right > box.right + 1).map((child) => `${child.tagName}.${child.className}`.slice(0, 80))
            return { outside, overflow: el.scrollWidth - el.clientWidth, wide }
          })
          expect(fit.outside, `children inside the detail card, ${label}`).toEqual([])
          expect(fit.overflow, `detail card overflow, ${label}: ${fit.wide.join(' | ')}`).toBeLessThanOrEqual(2)
          expect(await pageOverflow(page), `document overflow, ${label}`).toBeLessThanOrEqual(2)
          expect(await page.getByRole('region', { name: 'Audit list' }).evaluate((el) => el.scrollWidth - el.clientWidth), `list overflow, ${label}`).toBeLessThanOrEqual(2)
        }
      }
    })
  }

  type Story = { name: string; before: string[] }
  const DC5_STORY: Story[] = [
    { name: 'Pro', before: [] }, { name: 'Com', before: ['Pro'] },
    ...['Aft', 'Aik', 'Gep', 'Kak', 'Mna', 'Mzh', 'Ykn'].map(name => ({ name, before: ['Com'] })),
    { name: 'Side', before: [] },
  ]
  const ENDINGS_STORY: Story[] = [
    { name: 'Prologue', before: [] }, { name: 'Common', before: ['Prologue'] },
    { name: 'A route with a long name', before: ['Common'] }, { name: 'A good', before: ['A route with a long name'] },
    { name: 'B', before: ['Common'] }, { name: 'B good', before: ['B'] }, { name: 'True', before: ['A good', 'B good'] },
    { name: 'Side story', before: [] },
  ]

  /** The Routes tab with a story of its own: 12 scripts a route, two in none. Answers a save and hands over its body. */
  async function mockRoutesTab(page: PwPage, story: Story[]) {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    const saved: { routes: Story[] }[] = []
    let routes = story.map((route, at) => ({ ...route, scripts: Array.from({ length: 12 }, (_, i) => at * 12 + i + 1) }))
    const files = Array.from({ length: story.length * 12 + 2 }, (_, i) => ({
      id: i + 1, relative_path: `data/dc5_${(story[Math.floor(i / 12)]?.name ?? 'extra').toLowerCase().replaceAll(' ', '_')}196011${String(i % 12 + 10)}a.ks.scn`,
      lines: 541, by_status: {}, triage: 0,
    }))
    await page.route('**/api/projects/layout/files', route => route.fulfill({ json: files }))
    await page.route('**/api/projects/layout', async route => {
      if (route.request().method() === 'PATCH') {
        saved.push(route.request().postDataJSON())
        routes = saved.at(-1)!.routes as typeof routes
      }
      const answer = await page.request.get('/api/projects/layout')
      await route.fulfill({ json: { ...await answer.json(), routes } })
    })
    return saved
  }

  for (const theme of ['light', 'dark']) {
    test(`routes: the flowchart fits from 896 to 1440 px in ${theme}, the panel beside it from 1280 px`, async ({ page }) => {
      await mockRoutesTab(page, DC5_STORY)
      for (const width of INSPECTOR_WIDTHS) {
        await page.setViewportSize({ width, height: 900 })
        await page.goto('/p/layout/reference?tab=routes')
        await setTheme(page, theme)
        const chart = page.getByRole('region', { name: 'Flowchart' })
        await chart.getByRole('button', { name: /^Aik/ }).click()
        expect(await sweep(page), `at ${width}px`).toEqual([]) // it also finds a chart that scrolls sideways
        const cut = await chart.locator('li span').evaluateAll(els => els.filter(el => {
          const text = document.createRange()
          text.selectNodeContents(el)
          return text.getBoundingClientRect().width > el.getBoundingClientRect().width // scrollWidth rounds a cut of half a pixel away
        }).map(el => el.textContent))
        expect(cut, `cut texts at ${width}px`).toEqual([])
        const [left, right] = [await page.getByRole('region', { name: 'Route list' }).boundingBox(), await page.getByRole('region', { name: 'Aik', exact: true }).boundingBox()]
        expect(right!.x > left!.x + left!.width, `panel beside the chart at ${width}px`).toBe(width >= 1280)
      }
    })
  }

  test('routes: joins and a story of its own stay readable, on a 390 px phone as a tree', async ({ page }) => {
    await mockRoutesTab(page, ENDINGS_STORY)
    for (const width of [390, 896, 1440]) {
      await page.setViewportSize({ width, height: 844 })
      await page.goto('/p/layout/reference?tab=routes')
      const chart = page.getByRole('region', { name: 'Flowchart' })
      await chart.getByRole('button', { name: /^True/ }).click()
      await expect(chart.locator('path[marker-end].stroke-indigo')).toHaveCount(7)
      const boxes = await chart.locator('li').evaluateAll(els => els.map(el => el.getBoundingClientRect().toJSON() as DOMRect))
      for (const [i, a] of boxes.entries()) {
        for (const b of boxes.slice(i + 1)) {
          expect(a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top, `cards apart at ${width}px`).toBe(true)
        }
      }
      expect(await pageOverflow(page), `document overflow at ${width}px`).toBeLessThanOrEqual(2)
      expect(await page.locator('main').evaluate(el => el.scrollWidth - el.clientWidth), `main sideways scroll at ${width}px`).toBeLessThanOrEqual(2)
    }
  })

  test('routes: a route added after another and one that depends on nothing are saved with what they read first', async ({ page }) => {
    const saved = await mockRoutesTab(page, DC5_STORY.slice(0, 3))
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto('/p/layout/settings/routes') // the old address
    await expect(page).toHaveURL(/\/reference\?tab=routes$/)
    await page.getByRole('button', { name: /^Aft/ }).click()
    await page.getByRole('button', { name: 'Add a route after Aft' }).click()
    await expect(page.getByRole('textbox', { name: 'Route name' })).toBeFocused()
    await page.keyboard.type('Finale')
    await expect(page.getByRole('button', { name: /^Remove / })).toHaveText(['Remove']) // Aft; what it reads first is not listed
    await expect(page.getByRole('combobox', { name: 'Route to read before Finale' })).toHaveCount(0)
    await page.getByRole('button', { name: 'Add route' }).click()
    await page.keyboard.type('Side story')
    await page.getByRole('button', { name: 'Save' }).click()
    await expect(page.getByRole('status').filter({ hasText: 'Saved' })).toBeVisible()
    expect(saved[0].routes.map(({ name, before }) => [name, before])).toEqual([
      ['Pro', []], ['Com', ['Pro']], ['Aft', ['Com']], ['Finale', ['Aft']], ['Side story', []],
    ])
  })

  for (const theme of ['light', 'dark']) {
    test(`routes: what Link routes added fits with its reasons in ${theme}, on a 390 px phone too`, async ({ page }) => {
      await mockRoutesTab(page, DC5_STORY)
      const line = { why: 'The hero wakes up in the house of the last heroine and remembers every spring he spent with the others.' }
      await page.route('**/routes/order', route => route.fulfill({ json: { id: 'c1' } }))
      await page.route('**/routes/order/c1', route => route.fulfill({ json: { done: true, answers: 3, error: null, links: [
        { ...line, route: 'Gep', reads: 'Aik', line_id: 1402, quote: '二つの世界を、この目で見てきた。だからこそ、もう一度だけこの桜の下に立っていたいと、そう思ったのだ。' },
        { ...line, route: 'Gep', reads: 'Mna', line_id: 1403, quote: 'あの春の日に交わした約束を、俺はまだ覚えている。' },
      ], unproven: [{ route: 'Aft', reads: 'Gep' }, { route: 'Side', reads: 'Ykn' }] } }))
      for (const width of [390, 896, 1280, 1440]) {
        await page.setViewportSize({ width, height: 900 })
        await page.goto('/p/layout/reference?tab=routes')
        await setTheme(page, theme)
        await page.getByRole('button', { name: 'Link routes' }).click()
        await expect(page.getByRole('status').filter({ hasText: '2 links added: Gep. Not proven: Aft after Gep, Side after Ykn' })).toBeVisible()
        await expect(page.getByRole('link', { name: /^Open line #140/ })).toHaveCount(2)
        expect(await pageOverflow(page), `document overflow at ${width}px`).toBeLessThanOrEqual(2)
        if (width >= 896) expect(await sweep(page), `at ${width}px`).toEqual([])
        if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/order-${theme}-${width}.png` })
      }
    })
  }

  test('routes: the scripts can be moved from anywhere in the list, and the keyboard never lands under their heading', async ({ page }) => {
    await mockRoutesTab(page, DC5_STORY)
    for (const width of [390, 700, 896, 1280]) { // one column that scrolls as a whole, two of them, two that scroll alone, the narrow panel
      await page.setViewportSize({ width, height: 700 })
      await page.goto('/p/layout/reference?tab=routes')
      await page.getByRole('button', { name: /^Aik/ }).click()
      const rows = page.getByRole('list', { name: '12 scripts in reading order' }).getByRole('listitem')
      await rows.nth(11).getByRole('checkbox').click()
      await expect(page.getByRole('combobox', { name: 'Move 1 script to' })).toBeInViewport({ ratio: 1 })
      for (let steps = 0; steps < 33; steps++) { // back up through every row: a box and two arrows each
        await page.keyboard.press('Shift+Tab')
        const [text, top, bottom, opacity] = await page.evaluate(() => {
          const at = document.activeElement!
          const heading = at.closest('ol')!.previousElementSibling!
          const arrows = at.closest('li')!.querySelector('button')!.parentElement!.parentElement!
          return [at.getAttribute('aria-label'), at.getBoundingClientRect().top, heading.getBoundingClientRect().bottom, getComputedStyle(arrows).opacity] as const
        })
        expect(top, `${text} at ${width}px`).toBeGreaterThanOrEqual(bottom - 1)
        if (text) expect(opacity, `${text} is seen at ${width}px`).toBe('1')
      }
    }
  })

  test('routes: a script is dragged to another place and saved there', async ({ page }) => {
    const saved = await mockRoutesTab(page, DC5_STORY.slice(0, 3))
    await page.setViewportSize({ width: 1280, height: 900 })
    await page.goto('/p/layout/reference?tab=routes')
    const rows = page.getByRole('region', { name: 'Pro', exact: true }).getByRole('listitem')
    await expect(rows).toHaveCount(12)
    const height = (await rows.nth(3).boundingBox())!.height
    await rows.nth(0).dragTo(rows.nth(3), { targetPosition: { x: 60, y: height - 6 } }) // below the fourth
    await rows.nth(11).dragTo(rows.nth(0), { targetPosition: { x: 60, y: 6 } }) // above the first
    await expect(rows.nth(0)).toContainText('1data/dc5_pro19601121a')
    await page.getByRole('button', { name: 'Save' }).click()
    await expect(page.getByRole('status').filter({ hasText: 'Saved' })).toBeVisible()
    expect((saved[0].routes[0] as Story & { scripts: number[] }).scripts).toEqual([12, 2, 3, 4, 1, 5, 6, 7, 8, 9, 10, 11])
  })

  const HOME_LONG_NAME = '霧ヶ原灯里'.repeat(6).slice(0, 28) // 28 letters, no ・
  const HOME_LONG_WHY = 'The samples render this in two ways, and the story leans to the second of them. '.repeat(6)

  /** What two Reference runs and one audit added, and 20 speakers who lack details. */
  function referenceHomeAnswer() {
    const row = (id: number, page: string, japanese: string, english: string) =>
      ({ id, page, item: page === 'style-guide' ? null : `${page === 'glossary' ? 'e' : 'c'}${id}`, japanese, english, why: id % 2 ? HOME_LONG_WHY : 'A fixed name.' })
    const group = (job_id: number, kind: string, rows: object[]) => ({ job_id, kind, started_at: `2026-12-${job_id + 10}T10:20:00Z`, rows })
    return {
      added: [
        group(12, 'prepare', [row(101, 'glossary', '潮見坂', 'Shiomi Slope'), row(102, 'characters', '白瀬', 'Shirase'), row(103, 'style-guide', '', 'Style guide')]),
        group(9, 'prepare', [row(104, 'glossary', '灯台通り', 'Lighthouse Street'), row(105, 'glossary', '夕凪祭', 'Evening Calm Festival')]),
        group(7, 'audit', [row(106, 'glossary', '鐘楼', 'Bell Tower'), row(107, 'characters', '司書', 'Librarian')]),
      ],
      missing: Array.from({ length: 20 }, (_, i) => ({ id: 200 + i, name: `Neighbour ${i + 1}`, lacks: i % 2 ? ['gender'] : ['gender', 'style'] })),
    }
  }

  /** The Reference page with 4, 2 and 7 waiting. `state` is its run or runs; the sidebar's counts come with the project. */
  async function mockReferenceHome(page: PwPage, state: { job: object | null; audit_job: object | null }) {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    const base = '**/api/projects/layout'
    const tabs = { glossary: 4, characters: 2, style_guide: 0, audit: 7 }
    const inUse = { glossary: 12040, characters: 138, auto_named: 112, style_guide_chars: 9876, style_guide_max: 10000, routes: 24, route_scripts: 1340 }
    const english = 'Kirigahara Akari of the third floor music room, who keeps the spare keys and never says where they are'
    const proposal = (id: number, kind: string, key: string, payload: object) => ({
      id, kind, key, status: 'pending', note: id === 1 ? HOME_LONG_WHY : null, samples: [], created_at: '2026-12-05T00:00:00Z', decided_at: null, payload,
    })
    const glossary = [HOME_LONG_NAME, '星見台', '灯守り', '放課後の会'].map((key, i) => proposal(i + 1, 'glossary', key, { english: i ? 'Hoshimidai Observatory' : english, category: 'concept', forms: [] }))
    const proposals: Record<string, object[]> = {
      glossary, character: [proposal(11, 'character', '店長の娘さん', { name: english, is_new: true, style: '', held: { name_en: '', gender: '', notes: '' }, line_count: 12, sample_line_ids: [] })],
    }
    const [term] = auditFixture().items
    const terms = Array.from({ length: 7 }, (_, i) => ({ ...term, id: 20 + i, key: `${term.key.slice(0, i ? 4 : 28)}${i}` }))
    const project = await (await page.request.get('/api/projects/layout')).json()
    await page.route(base, route =>
      route.request().method() === 'GET' ? route.fulfill({ json: { ...project, reference_waiting: tabs } }) : route.continue())
    await page.route(`${base}/reference/state`, route => route.fulfill({ json: { ...state, tabs, in_use: inUse, accept_all: 3, reject_all: 5, declined: 0 } }))
    await page.route(`${base}/reference/home`, route => route.fulfill({ json: referenceHomeAnswer() }))
    await page.route(`${base}/proposals?*`, route => {
      const items = proposals[new URL(route.request().url()).searchParams.get('kind')!] ?? []
      return route.fulfill({ json: { job: null, total: items.length, items } })
    })
    await page.route(`${base}/glossary/pending-forms`, route => route.fulfill({ json: [] }))
    await page.route(`${base}/glossary/flags`, route => route.fulfill({ json: [] }))
    await page.route(`${base}/speakers`, route => route.fulfill({ json: [{ speaker: '店主', lines: 18 }] }))
    await page.route(`${base}/characters`, route => route.fulfill({ json: [] }))
    await page.route(`${base}/audit?*`, route => route.fulfill({
      json: { job: null, items: new URL(route.request().url()).searchParams.get('status') === 'pending' ? terms : [] },
    }))
    return terms.map(t => t.key)
  }

  const jobAt = (status: string, over: object) => ({
    id: 7, status, chunks_done: 3, chunks_total: 12, errors: 0, error: null, runner: { name: 'a-runner-with-a-rather-long-name' },
    started_at: '2026-12-28T10:20:00Z', finished_at: '2026-12-28T10:24:40Z', summary: { proposed: 1234 }, ...over,
  })
  const FAILED_RUN = `The runner answered with an error: E:\\very\\long\\path\\without\\spaces\\${'x'.repeat(110)} was not found. Try again.`.padEnd(200, '.')
  const REFERENCE_CASES = [
    { name: 'a failed run', says: FAILED_RUN, state: { job: jobAt('failed', { error: FAILED_RUN }), audit_job: null } },
    {
      name: 'a live run beside an ended audit', says: 'Proposed so far',
      state: {
        job: jobAt('running', { finished_at: null, summary: { proposed: 1234, step: { kind: 'batches', runner: 'a-runner-with-a-rather-long-name', count: null } } }),
        audit_job: jobAt('done', { id: 6, summary: { audit: { checked: 812 } } }),
      },
    },
  ]

  /** How many lines of text each element has. */
  const lineCounts = (items: PwLocator) => items.evaluateAll(els => els.map(el => {
    const range = document.createRange()
    range.selectNodeContents(el)
    const tops: number[] = []
    for (const rect of range.getClientRects()) if (rect.width && !tops.some(top => Math.abs(top - rect.top) <= 6)) tops.push(rect.top)
    return tops.length
  }))
  /** Japanese, English and reason of every row of the Decision list. */
  const decisionCells = (list: PwLocator) => list.locator('li > a').evaluateAll(els => els.map(el => [...el.children].slice(0, 3).map(cell => {
    const { x, y, bottom, height } = cell.getBoundingClientRect()
    return {
      x, y, bottom, height, text: cell.textContent!, line: parseFloat(getComputedStyle(cell).lineHeight),
      hidden: cell.scrollHeight - cell.clientHeight,
      spill: cell.scrollWidth - cell.clientWidth, // text past the cell's own edge; the cell itself always ends before the next column
    }
  })))
  const overflowY = (box: PwLocator) => box.evaluate(el => el.scrollHeight - el.clientHeight)
  const REFERENCE_SIZES = [[390, 900], [896, 900], [1280, 900], [1366, 768], [1440, 900]]

  for (const theme of ['light', 'dark']) {
    for (const { name, says, state } of REFERENCE_CASES) {
      test(`Reference with ${name} and work waiting fits from 390 to 1440 px in ${theme}`, async ({ page }) => {
        const terms = await mockReferenceHome(page, state)
        for (const [width, height] of REFERENCE_SIZES) {
          const at = `at ${width} x ${height}`
          await page.setViewportSize({ width, height })
          await page.goto('/p/layout/reference')
          await setTheme(page, theme)
          const main = page.getByRole('main')
          const list = main.locator('[role="region"][aria-label="Decision list"]')
          const missing = main.locator('[role="region"][aria-label="Missing details"]')
          const headings = list.getByRole('heading', { level: 3 })
          await expect(headings).toHaveText(['Waiting for you 13', /^Added .*2026/, /^Added .*2026/, /^Added by the term audit /])
          const waiting = list.locator('section').first()
          await expect(waiting.getByRole('link')).toHaveCount(13)
          await expect(waiting.locator('a[href*="tab=audit"]')).toHaveCount(7)
          for (const term of terms) await expect(waiting.getByRole('link').filter({ hasText: term })).toHaveCount(1)
          await expect(list.getByRole('link')).toHaveCount(20)
          await expect(main.getByRole('link', { name: /more in/ })).toHaveCount(0)
          await expect(missing.getByRole('link')).toHaveCount(20)
          await expect(main.getByText(says)).toBeVisible()

          expect(await sweep(page), at).toEqual([])
          expect(await main.evaluate(el => el.scrollWidth - el.clientWidth), `main sideways scroll ${at}`).toBeLessThanOrEqual(2)
          expect(await list.evaluate(el => el.scrollWidth - el.clientWidth), `list sideways scroll ${at}`).toBeLessThanOrEqual(0)

          // What the sweep leaves to this test: pills, group headings and header cells stay on one line.
          const pills = waiting.locator('a > span:nth-of-type(4) > span')
          await expect(pills).toHaveCount(6) // 4 terms, a character and an unnamed speaker; a pending audit term has none
          expect(await lineCounts(pills), `pills ${at}`).toEqual(Array(6).fill(1))
          expect(await lineCounts(headings), `group headings ${at}`).toEqual(Array(4).fill(1))
          const head = list.locator('div[aria-hidden="true"] > span')
          await expect(head).toHaveText(['Japanese', 'English', 'Why'])
          if (width > 720) expect(await lineCounts(head), `header cells ${at}`).toEqual([1, 1, 1])
          else for (const cell of await head.all()) await expect(cell).toBeHidden()

          const rows = await decisionCells(list)
          expect(rows).toHaveLength(20)
          // The columns of all groups start at the same places; on a phone the reason stands under the other two.
          const [first] = rows
          for (const [japanese, english, why] of rows) {
            expect(Math.abs(english.x - first[1].x), `English of ${japanese.text} ${at}`).toBeLessThanOrEqual(1)
            expect(Math.abs(why.x - (width > 720 ? first[2].x : first[0].x)), `reason of ${japanese.text} ${at}`).toBeLessThanOrEqual(1)
            expect(japanese.spill, `Japanese inside its column, ${japanese.text} ${at}`).toBeLessThanOrEqual(0)
            expect(english.spill, `English inside its column, ${japanese.text} ${at}`).toBeLessThanOrEqual(0)
            expect(why.height, `reason in two lines ${at}`).toBeLessThanOrEqual(2 * why.line + 1)
            if (japanese.text && english.text) expect(Math.abs(japanese.y - english.y), `Japanese beside English, ${japanese.text} ${at}`).toBeLessThanOrEqual(6)
            if (width <= 720) expect(why.y, `reason below, ${japanese.text} ${at}`).toBeGreaterThanOrEqual(Math.max(japanese.bottom, english.bottom) - 1)
          }
          const long = rows.filter(([, , why]) => why.text === HOME_LONG_WHY.trim() || why.text === HOME_LONG_WHY)
          expect(long.length, `long reasons ${at}`).toBeGreaterThan(1)
          for (const [, , why] of long) expect(why.hidden, `the long reason is cut ${at}`).toBeGreaterThan(0)
          const [japanese] = rows.find(([cell]) => cell.text === HOME_LONG_NAME)!
          expect(japanese.height, `the long name wraps ${at}`).toBeGreaterThanOrEqual(1.5 * japanese.line)

          if (width <= 1000) { // stacked: the panel is a box that scrolls inside
            const panel = main.getByRole('region', { name: 'Decisions', exact: true })
            expect((await panel.boundingBox())!.height, `height of the panel ${at}`).toBeCloseTo(620, 0)
            expect(await overflowY(list), `the panel scrolls inside ${at}`).toBeGreaterThan(0)
          }

          if (width >= 1366) {
            expect(await overflowY(main), `page scroll ${at}`).toBe(0)
            expect(await overflowY(list), `the decisions scroll ${at}`).toBeGreaterThan(0)
            expect(await overflowY(missing), `Missing details scrolls ${at}`).toBeGreaterThan(0)
          }

          if (width === 896) { // icons only: one Reference count, the sum of 4, 2 and 7, whole inside the list that holds it
            const rail = page.getByRole('navigation', { name: 'Project' })
            await expect(rail.getByRole('link', { name: /^Glossary/ })).toHaveCount(0)
            const badge = rail.getByRole('link', { name: /^Reference/ }).getByText('13', { exact: true })
            await expect(badge).toBeInViewport({ ratio: 1 })
            const cut = await badge.evaluate(el => {
              const own = el.getBoundingClientRect(), box = el.closest('.overflow-y-auto')!.getBoundingClientRect()
              return Math.max(box.left - own.left, own.right - box.right, box.top - own.top, own.bottom - box.bottom)
            })
            expect(cut, `Reference count cut ${at}`).toBeLessThanOrEqual(0)
          }
          if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/reference-${name.replaceAll(' ', '-')}-${theme}-${width}.png` })
        }
      })
    }
  }

  test('Reference: in a low window the right column scrolls and the page does not', async ({ page }) => {
    await mockReferenceHome(page, REFERENCE_CASES[1].state)
    await page.setViewportSize({ width: 1280, height: 600 })
    await page.goto('/p/layout/reference')
    const main = page.getByRole('main')
    const side = main.getByRole('complementary', { name: 'Reference details' })
    await expect(side.locator('[role="region"][aria-label="Missing details"] a')).toHaveCount(20)
    await expect(side.getByText('Proposed so far')).toBeVisible()
    await expect(side.getByText('Terms checked')).toBeVisible()
    expect(await overflowY(side), 'the right column scrolls').toBeGreaterThan(0)
    expect(await overflowY(main), 'the page does not').toBe(0)
    await side.evaluate(el => { el.scrollTop = el.scrollHeight })
    await expect(side.getByRole('heading', { level: 2, name: 'Missing details' })).toBeInViewport({ ratio: 1 })
  })

  test('Reference: Back returns to the same place in the Decision list', async ({ page }) => {
    await mockReferenceHome(page, NO_RUN)
    // More rows than a group shows at first.
    const rows = Array.from({ length: 60 }, (_, i) => ({ id: 300 + i, page: 'glossary', item: `e${300 + i}`, japanese: `坂道${i + 1}`, english: `Slope ${i + 1}`, why: 'A fixed name.' }))
    await page.route('**/api/projects/layout/reference/home', route => route.fulfill({ json: { added: [{ job_id: 12, kind: 'prepare', started_at: '2026-12-22T10:20:00Z', rows }], missing: [] } }))
    await page.setViewportSize({ width: 1280, height: 900 })
    await page.goto('/p/layout/reference')
    const list = page.getByRole('main').locator('[role="region"][aria-label="Decision list"]')
    const chip = page.getByRole('group', { name: 'Filter decisions' }).getByRole('button', { name: 'Glossary' })
    await chip.click()
    await list.getByRole('button', { name: 'Show all 60' }).click()
    const shown = await list.getByRole('link').count()
    const row = list.getByRole('link').filter({ hasText: 'Slope 55' })
    await row.scrollIntoViewIfNeeded()
    const top = await list.evaluate(el => el.scrollTop)
    expect(top).toBeGreaterThan(0)
    await row.click()
    await expect(page.getByRole('heading', { level: 1, name: 'Glossary' })).toBeVisible()
    await page.goBack()
    await expect(chip).toHaveAttribute('aria-pressed', 'true')
    await expect(list.getByRole('link')).toHaveCount(shown)
    await expect.poll(async () => Math.abs(await list.evaluate(el => el.scrollTop) - top)).toBeLessThanOrEqual(3)
  })

  async function expectArrowInLine(nav: PwLocator) {
    const centre = async (target: PwLocator) => { const box = (await target.boundingBox())!; return box.x + box.width / 2 }
    const number = nav.locator('a > span').filter({ hasText: /^\d$/ }).first()
    const arrow = nav.getByRole('button', { name: 'Reference pages' })
    const [at, under] = [await centre(arrow), await centre(number)]
    expect(Math.abs(at - under), `arrow at ${at}, number at ${under}`).toBeLessThanOrEqual(1)
  }

  for (const folded of [false, true]) {
  test(`at 1280 x 640 the sidebar keeps the current Reference ${folded ? 'row, folded,' : 'page'} in view when the run card arrives, and Settings stays`, async ({ page }) => {
    if (folded) await page.addInitScript(() => localStorage.setItem('tsumugi.nav.reference-folded', 'true'))
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    await page.setViewportSize({ width: 1280, height: 640 })
    let arrive!: () => void
    const held = new Promise<void>(resolve => { arrive = resolve }) // the card must come after the page, as with a slow server
    await page.route('**/api/projects/layout/jobs/latest', async route => {
      await held
      const response = await route.fetch()
      await route.fulfill({ response, json: { ...(await response.json()), status: 'running', pausing: false, started_at: '2026-12-23T01:00:00Z', finished_at: null } })
    })
    await page.goto('/p/layout/reference?tab=routes')
    const rail = page.getByRole('navigation', { name: 'Project' })
    // Folded, the page's own row is gone and Reference stands for it.
    const current = rail.getByRole('link', { name: folded ? /^Reference/ : 'Routes' })
    await expect(current).toHaveAttribute('aria-current', folded ? 'true' : 'page')
    if (folded) {
      await expect(rail.getByRole('link', { name: 'Routes' })).toHaveCount(0)
      await expectArrowInLine(rail)
    }
    await expect(current).toBeInViewport({ ratio: 0.99 })
    const scrolled = () => current.evaluate(el => el.closest('.overflow-y-auto')!.scrollTop)
    expect(await scrolled(), 'the current item needs no scrolling yet').toBe(0)
    arrive()
    await expect(rail.getByRole('link').filter({ has: page.getByRole('progressbar', { name: 'Run progress' }) })).toBeInViewport({ ratio: 1 })
    // The folded list is short enough to need no scrolling.
    if (!folded) await expect.poll(scrolled, { message: 'the shorter list scrolls' }).toBeGreaterThan(0)
    await expect(current).toBeInViewport({ ratio: 0.99 })
    await expect(rail.getByRole('link', { name: 'Settings' })).toBeInViewport({ ratio: 1 })
  })
  }

  const NAV_PAGES = [/^Reference/, /^Glossary/, /^Characters/, /^Style guide/, /^Audit/, /^Routes/]
  const NO_RUN = { job: null, audit_job: null }

  /** The sidebar with icons only: Reference's icon, and the menu it opens. */
  function referenceIcon(page: PwPage) {
    const rail = page.getByRole('navigation', { name: 'Project' })
    const menu = rail.getByRole('group', { name: 'Reference', exact: true })
    return { icon: rail.locator('a[aria-expanded]'), menu, links: menu.getByRole('link') }
  }

  async function expectAllInWindow(links: PwLocator) {
    await expect(links).toHaveText(NAV_PAGES)
    for (const link of await links.all()) await expect(link).toBeInViewport({ ratio: 1 })
  }

  test('reference: at 896 x 500 hovering the icon opens the menu, and the pointer can go into it', async ({ page }) => {
    await mockReferenceHome(page, NO_RUN)
    await page.setViewportSize({ width: 896, height: 500 })
    await page.goto('/p/layout/reference?tab=glossary')
    await expect(page.getByRole('heading', { level: 1, name: 'Glossary' })).toBeVisible()
    const { icon, menu, links } = referenceIcon(page)
    await expect(menu).toHaveCount(0)
    await icon.hover()
    await expectAllInWindow(links)
    const routes = menu.getByRole('link', { name: /^Routes/ })
    const box = (await routes.boundingBox())!
    const x = box.x + box.width / 2, y = box.y + box.height / 2
    await page.mouse.move(x, y, { steps: 10 })
    await page.waitForTimeout(400) // twice the time the menu waits before it closes
    await expect(menu).toBeVisible()
    await page.mouse.down()
    await page.mouse.up()
    await expect(page).toHaveURL(/\?tab=routes$/)
    await expect(menu).toHaveCount(0)
  })

  test('reference: in a low window the menu moves up so that all of it is inside', async ({ page }) => {
    await mockReferenceHome(page, NO_RUN)
    // Without a runner the sidebar has no Assistant. With it the part below the list is as high as the menu, which then always fits.
    await page.route(/\/api\/projects\/layout\/assistant(\?|$)/, async route => {
      const response = await route.fetch()
      await route.fulfill({ response, json: { ...(await response.json()), runner: { name: null, ok: false } } })
    })
    // The list is then only a few pixels high and the icon sits near the top: a menu beside it would end below the window.
    const height = 230
    await page.setViewportSize({ width: 896, height })
    await page.goto('/p/layout/reference?tab=glossary')
    await expect(page.getByRole('heading', { level: 1, name: 'Glossary' })).toBeVisible()
    await expect(page.getByRole('button', { name: 'Assistant' })).toHaveCount(0)
    const { icon, menu, links } = referenceIcon(page)
    await icon.scrollIntoViewIfNeeded()
    await icon.hover()
    await expectAllInWindow(links)
    const iconTop = (await icon.boundingBox())!.y
    const menuHeight = (await menu.boundingBox())!.height
    expect(iconTop - 5 + menuHeight, 'the menu beside the icon would run past the window').toBeGreaterThan(height)
  })

  test('reference: a first tap on the icon opens the menu and stays on the page', async ({ browser }) => {
    const context = await browser.newContext({ hasTouch: true, viewport: { width: 896, height: 500 } })
    const page = await context.newPage()
    await mockReferenceHome(page, NO_RUN)
    await page.goto('/p/layout/reference?tab=glossary')
    await expect(page.getByRole('heading', { level: 1, name: 'Glossary' })).toBeVisible()
    const { icon, links } = referenceIcon(page)
    await icon.tap()
    await expectAllInWindow(links)
    await expect(page).toHaveURL(/\?tab=glossary$/)
    await context.close()
  })

  test('reference: on a 390 px phone the drawer lists the five pages in one height, and folds them', async ({ page }) => {
    await mockAuditTab(page)
    await page.setViewportSize({ width: 390, height: 844 })
    await page.goto('/p/layout/reference?tab=audit')
    await expect(page.getByRole('heading', { level: 1, name: 'Audit' })).toBeVisible()
    expect(await page.getByRole('main').evaluate((el) => el.scrollWidth - el.clientWidth), 'main sideways scroll').toBeLessThanOrEqual(2)
    await page.getByRole('button', { name: 'Open navigation' }).click()
    const pages = page.getByRole('dialog', { name: 'Project navigation' }).getByRole('group', { name: 'Reference pages' }).getByRole('link')
    await expect(pages).toHaveText([/^Glossary/, /^Characters/, /^Style guide/, /^Audit/, /^Routes/])
    const heights = await pages.evaluateAll((els) => els.map((el) => Math.round(el.getBoundingClientRect().height)))
    expect(new Set(heights).size, `row heights ${heights.join(', ')}`).toBe(1)
    const current = pages.filter({ hasText: 'Audit' })
    await expect(current).toHaveAttribute('aria-current', 'page')
    await expect(current).toBeInViewport({ ratio: 0.99 })

    const drawer = page.getByRole('dialog', { name: 'Project navigation' })
    const reference = drawer.getByRole('link', { name: /^Reference/ })
    await drawer.getByRole('button', { name: 'Reference pages' }).click()
    await expect(pages).toHaveCount(0)
    await expect(drawer).toBeVisible()
    await expect(reference).toHaveAttribute('aria-current', 'true')
    await expectArrowInLine(drawer)

    await page.reload()
    await page.getByRole('button', { name: 'Open navigation' }).click()
    await expect(drawer.getByRole('button', { name: 'Reference pages' })).toHaveAttribute('aria-expanded', 'false')
    await expect(pages).toHaveCount(0)
    await expect(reference).toHaveAttribute('aria-current', 'true')
  })

  test('reference: a sidebar click with unsaved edits asks first, in the rail and in the phone drawer', async ({ page }) => {
    await mockStyleGuideTab(page)
    for (const width of [1440, 390]) {
      await page.setViewportSize({ width, height: 844 })
      await page.goto('/p/layout/reference?tab=style-guide')
      await page.getByRole('button', { name: 'Edit', exact: true }).click()
      const text = page.getByRole('textbox', { name: 'Style guide' })
      await text.fill('Keep honorifics, unsaved.')
      const glossary = async () => {
        if (width === 390) await page.getByRole('button', { name: 'Open navigation' }).click()
        const nav = width === 390 ? page.getByRole('dialog', { name: 'Project navigation' }) : page.getByRole('navigation', { name: 'Project' })
        await nav.getByRole('link', { name: /^Glossary/ }).click()
      }
      const prompt = page.getByRole('alertdialog', { name: 'Discard unsaved changes?' })
      await glossary()
      await prompt.getByRole('button', { name: 'Stay' }).click()
      await expect(prompt, `at ${width}px`).toBeHidden()
      await expect(page).toHaveURL(/\?tab=style-guide$/)
      await expect(text).toHaveValue('Keep honorifics, unsaved.')
      await glossary()
      await prompt.getByRole('button', { name: 'Discard' }).click()
      await expect(page).toHaveURL(/\?tab=glossary$/)
      await expect(page.getByRole('heading', { level: 1, name: 'Glossary' })).toBeVisible()
    }
  })

  test('prompts: the stage tab row scrolls inside itself on a 390 px phone, one line per tab', async ({ page }) => {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    await page.setViewportSize({ width: 390, height: 844 })
    await page.goto('/p/layout/settings/prompts')
    const tabs = page.getByRole('tablist', { name: 'Prompt stages' })
    await expect(tabs.getByRole('tab').first()).toBeVisible()
    const heights = await tabs.getByRole('tab').evaluateAll((els) => els.map((el) => Math.round(el.getBoundingClientRect().height)))
    expect(new Set(heights).size, `tab heights ${heights.join(', ')}`).toBe(1)
    expect(await tabs.evaluate((el) => el.scrollWidth > el.clientWidth), 'the tab row scrolls').toBe(true)
    expect(await page.locator('main').evaluate((el) => el.scrollWidth - el.clientWidth), 'main sideways scroll').toBeLessThanOrEqual(2)
    expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), 'page sideways scroll').toBeLessThanOrEqual(2)
  })

  test('reference: a long detail scrolls inside its card and keeps the page padding', async ({ page }) => {
    await mockAuditTab(page)
    await page.setViewportSize({ width: 1440, height: 600 })
    await page.goto(`/p/layout/reference?tab=audit&item=a${AUDIT_IDS.waiting}`)
    const detail = page.getByRole('region', { name: 'Audit detail' })
    await expect(detail.locator('li[data-row] [lang="ja"]').first()).toBeVisible()
    const fit = await detail.evaluate((el) => ({
      inside: el.getBoundingClientRect().bottom - el.parentElement!.getBoundingClientRect().bottom,
      scrolls: el.scrollHeight - el.clientHeight,
    }))
    expect(fit.scrolls, 'the detail is long enough to need scrolling').toBeGreaterThan(0)
    expect(fit.inside, 'detail bottom inside its grid').toBeLessThanOrEqual(1)
    expect(await page.locator('main').evaluate((el) => el.scrollHeight - el.clientHeight), 'main does not scroll').toBeLessThanOrEqual(1)
  })

  test('audit: on a 390 px phone the list shows first and Back to list returns to it', async ({ page }) => {
    await mockAuditTab(page)
    await page.setViewportSize({ width: 390, height: 844 })
    await page.goto('/p/layout/reference?tab=audit')
    const list = page.getByRole('region', { name: 'Audit list' })
    const detail = page.getByRole('region', { name: 'Audit detail' })
    await expect(list).toBeVisible()
    await expect(detail).toBeHidden()
    expect(await pageOverflow(page), 'overflow on the list').toBeLessThanOrEqual(2)
    await list.getByRole('button', { name: /Flagged/ }).click()
    await expect(detail).toBeVisible()
    await expect(list).toBeHidden()
    expect(await pageOverflow(page), 'overflow on the detail').toBeLessThanOrEqual(2)
    await detail.getByRole('button', { name: 'Back to list' }).click()
    await expect(list).toBeVisible()
    await expect(detail).toBeHidden()
    expect(new URL(page.url()).searchParams.has('item')).toBe(false)
    expect(await pageOverflow(page), 'overflow back on the list').toBeLessThanOrEqual(2)
  })

  for (const theme of ['light', 'dark']) {
    test(`audit: the flagged band is crimson-outlined in ${theme}`, async ({ page }) => {
      await mockAuditTab(page)
      await page.setViewportSize({ width: 1440, height: 900 })
      const outline = async (item: number) => {
        await page.goto(`/p/layout/reference?tab=audit&item=a${item}`)
        await setTheme(page, theme)
        const detail = page.getByRole('region', { name: 'Audit detail' })
        await expect(detail.locator('[lang="ja"]').first()).toBeVisible()
        return detail
      }
      const flagged = await outline(AUDIT_IDS.flagged)
      const heading = flagged.getByText('Flagged by the judge')
      await expect(heading).toBeVisible()
      const band = heading.locator('xpath=..')
      const style = await band.evaluate((el) => {
        const probe = document.createElement('div')
        document.body.append(probe)
        const resolve = (name: string) => {
          probe.style.borderColor = `var(${name})`
          return getComputedStyle(probe).borderTopColor
        }
        const cs = getComputedStyle(el)
        const result = { color: cs.borderTopColor, width: cs.borderTopWidth, bad: resolve('--bad-line'), rule: resolve('--rule') }
        probe.remove()
        return result
      })
      expect(style.width, `band outline width in ${theme}`).toBe('1px')
      expect(style.color, `band outline is the crimson line in ${theme}`).toBe(style.bad)
      expect(style.color, `band outline is not the plain rule in ${theme}`).not.toBe(style.rule)
      expect(await flagged.getByText('Two renderings tie.').evaluate((el, b) => b.contains(el), await band.elementHandle())).toBe(true)
      // A waiting term has no band.
      const waiting = await outline(AUDIT_IDS.waiting)
      await expect(waiting.getByText('Flagged by the judge')).toHaveCount(0)
      await expect(waiting.locator('.border-bad-line')).toHaveCount(0)
    })
  }

  test('over-wide rows shrink to fit until the font reaches its floor', async ({ page }) => {
    let rowLength = 52
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    await page.route('**/api/projects/layout/lines?*', async route => {
      const response = await route.fetch()
      const body = await response.json()
      body.items[1].preview = { lines: ['x'.repeat(rowLength)], fits: true, chars_per_line: 46, lines_per_box: 3, longest_row: rowLength }
      await route.fulfill({ response, json: body })
    })
    for (const length of [52, 60]) {
      rowLength = length
      await page.goto('/p/layout/lines')
      await page.locator('[data-index="1"]').click()
      const message = page.getByTestId('message-text')
      await expect(message).toHaveText('x'.repeat(length))
      await message.evaluate(el => { el.parentElement!.parentElement!.style.width = '320px' })
      const measured = await message.evaluate(el => ({
        font: parseFloat(getComputedStyle(el).fontSize),
        excess: el.parentElement!.scrollWidth - el.parentElement!.clientWidth,
      }))
      if (length === 52) {
        expect(measured.font).toBeGreaterThan(9)
        expect(measured.excess).toBeLessThanOrEqual(2)
      } else {
        expect(measured.font).toBe(9)
        expect(measured.excess).toBeGreaterThan(2)
      }
    }
  })

  test('the Triage game window starts level with the translation box, with or without a speaker', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    let speaker: string | null = null
    await page.route('**/api/projects/layout/lines/*/detail', async route => {
      const response = await route.fetch()
      const body = await response.json()
      body.line.speaker_raw = speaker
      body.line.preview = { lines: ['One row,', 'and another.'], fits: true, chars_per_line: 48, lines_per_box: 3, longest_row: 12 }
      await route.fulfill({ response, json: body })
    })
    for (const name of [null, 'Aneki']) {
      speaker = name
      await page.goto('/p/layout/triage')
      const gameWindow = page.getByTestId('message-text').locator('..')
      const top = async (el: typeof gameWindow) => (await el.boundingBox())!.y
      await expect(gameWindow).toBeVisible()
      const difference = await top(gameWindow) - await top(page.getByLabel('Translation', { exact: true }))
      expect(Math.abs(difference), `${name ?? 'narration'}: ${difference}px apart`).toBeLessThanOrEqual(2)
    }
  })

  test('?line= on the last row scrolls it fully into the grid at 896 x 500', async ({ page }) => {
    await page.setViewportSize({ width: 896, height: 500 })
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    const { total } = await (await page.request.get('/api/projects/layout/lines?limit=1')).json()
    const { items } = await (await page.request.get(`/api/projects/layout/lines?limit=1&offset=${total - 1}`)).json()
    await page.goto(`/p/layout/lines?line=${items[0].id}`)
    const row = page.locator(`[data-index="${total - 1}"]`)
    await expect(row).toBeVisible()
    const scroller = row.locator('xpath=../..')
    await page.waitForLoadState('networkidle')
    await page.waitForTimeout(500) // let the measured rows settle: the poll below must not catch a passing moment on the way
    await expect.poll(async () => {
      const inside = async (el: typeof row) => {
        const [box, area] = [await el.boundingBox(), await scroller.boundingBox()]
        return box!.y >= area!.y - 1 && box!.y + box!.height <= area!.y + area!.height + 1
      }
      const approve = row.getByRole('button', { name: 'Approve' })
      return (await inside(row)) && ((await approve.count()) === 0 || (await inside(approve)))
    }).toBe(true)
  })

  test('on a phone the row menu button shares the first line with the title', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 800 })
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    await page.goto('/')
    const row = page.getByRole('row').filter({ has: page.getByRole('link', { name: 'Layout' }) })
    const [menu, title] = [await row.getByRole('button', { name: /^More for/ }).boundingBox(), await row.getByRole('link', { name: 'Layout' }).boundingBox()]
    expect(menu!.y).toBeLessThan(title!.y + title!.height)
    expect(title!.y).toBeLessThan(menu!.y + menu!.height)
  })

  test('the Review warning tint remains visible on its select', async ({ page }) => {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    await page.route('**/api/projects/layout', async (route) => { // only the page sees Fluency on
      if (route.request().method() !== 'PATCH') return route.continue()
      const project = await (await page.request.get('/api/projects/layout')).json()
      await route.fulfill({ json: { ...project, ...route.request().postDataJSON() } })
    })
    await page.goto('/p/layout/settings/pipeline')
    await Promise.all([
      page.waitForResponse(r => r.url().endsWith('/api/projects/layout') && r.request().method() === 'PATCH' && r.ok()),
      page.getByLabel('Fluency runner').selectOption('fake'),
    ])
    const review = page.getByLabel('Review runner')
    await expect(page.getByRole('region', { name: 'Pipeline' }).getByRole('status')).toContainText('Review is off while Fluency is on.')
    const tint = await review.evaluate(() => {
      const marker = document.createElement('div')
      marker.className = 'bg-ochre-tint'
      document.body.append(marker)
      const color = getComputedStyle(marker).backgroundColor
      marker.remove()
      return color
    })
    await expect.poll(() => review.evaluate(el => getComputedStyle(el).backgroundColor)).toBe(tint)
  })

  for (const width of INSPECTOR_WIDTHS) {
    test(`pending extract approval fits at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 })
      await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
      await page.route('**/api/projects/layout/extract', route => route.fulfill({ json: { job_id: 98765, method: 'agent', runner: null, mode: 'approval', approval: { id: 1, program: 'a-very-long-program-name.exe', url: 'https://example.com/' + 'download'.repeat(20), sha256: 'a'.repeat(64), args: ['--input', 'a'.repeat(180)], reason: 'Extract raw scripts', state: 'pending' } } }))
      await page.route('**/api/projects/layout/jobs/98765/stream*', route => route.fulfill({ status: 200, contentType: 'text/event-stream', body: '' }))
      await page.goto('/p/layout/settings/game')
      await expect(page.getByRole('region', { name: 'Program approval' })).toBeVisible()
      expect(await sweep(page)).toEqual([])
    })
  }

  for (const width of INSPECTOR_WIDTHS) {
    test(`Scripts grid fits at ${width}px with inspector closed and open`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 })
      await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
      await page.goto('/p/layout/lines')
      const card = page.getByRole('region', { name: 'Lines' })
      const check = async () => {
        const overflow = await card.locator('*').evaluateAll(elements => elements.some(el => {
          const style = getComputedStyle(el)
          return /auto|scroll/.test(style.overflowX) && el.scrollWidth > el.clientWidth + 2
        }))
        expect(overflow).toBe(false)
      }
      await expect(page.locator('[data-index="0"]')).toBeVisible()
      await expect(page.getByRole('complementary', { name: /^Line \d+$/ })).toHaveCount(0)
      await check()
      expect(await sweep(page)).toEqual([])
      await page.locator('[data-index="0"]').click()
      await expect(page.getByRole('complementary', { name: /^Line \d+$/ })).toBeVisible()
      await check()
      expect(await sweep(page)).toEqual([])
    })
  }

  for (const theme of ['light', 'dark']) {
    for (const width of INSPECTOR_WIDTHS) {
      for (const searching of [false, true]) {
        test(`Scripts with a line open${searching ? ' while searching' : ''} fits at ${width}px in ${theme}`, async ({ page }) => {
          await page.setViewportSize({ width, height: 900 })
          await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
          await page.goto(searching ? '/p/layout/lines?q=%E6%88%A6' : '/p/layout/lines')
          await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
          await page.locator('[data-index="0"]').click()
          const card = page.getByRole('complementary', { name: /^Line \d+$/ })
          await expect(card).toBeVisible()
          await page.waitForLoadState('networkidle')
          expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), 'page overflow').toBeLessThanOrEqual(2)
          const [box, field] = [await card.boundingBox(), await page.getByRole('searchbox', { name: 'Search all scenes' }).boundingBox()]
          expect(Math.abs(box!.x + box!.width - (field!.x + field!.width)), 'search box right edge against the line card').toBeLessThanOrEqual(1)
          expect(Math.abs(box!.width - field!.width), 'search box width against the line card').toBeLessThanOrEqual(1)
          if (width >= 1280) {
            const tops = await card.locator('footer button').evaluateAll(els => els.map(el => Math.round(el.getBoundingClientRect().top)))
            expect(new Set(tops).size, 'line card footer buttons on one row').toBe(1)
          }
          expect(await sweep(page, 'lines')).toEqual([])
        })
      }
    }
  }

  for (const width of [896, 1024, 1280, 1440]) {
    for (const entry of PAGES) {
      test(`${entry.name} at ${width}px`, async ({ page }) => {
        await page.setViewportSize({ width, height: 900 })
        await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
        await page.goto(entry.path)
        await expect(page).toHaveURL(`http://127.0.0.1:8765${entry.path}`)
        await page.waitForLoadState('networkidle')
        if (entry.name === 'lines') await page.locator('[data-index="1"]').click()
        if (['triage', 'spot-check', 'lines'].includes(entry.name)) {
          const message = page.getByTestId('message-text')
          await expect(message).toBeVisible()
          expect(await message.evaluate(el => el.parentElement!.scrollWidth - el.parentElement!.clientWidth)).toBeLessThanOrEqual(2)
        }
        expect(await sweep(page)).toEqual([])
      })
    }
  }
  test('parser blocks and the add setting menu fit at both widths and themes', async ({ page }) => {
    const headers = { origin: 'http://127.0.0.1:8765' }
    await page.request.post('/api/session', { headers, data: { token: 'e2e-token' } })
    const config = { speaker_tag: 'Talk.name', speaker_tag_export: false, speaker_tag_shown_after_slash: true, speaker_tag_keep: ['心の声', '女子生徒Ａ・Ｂ'], hibiki_row_cap: 61 }
    // The layout project is Kirikiri, which refuses a macro mapping; only the page sees this one, as Hibiki with two tags.
    await page.route('**/api/projects/layout', async (route) => {
      if (route.request().method() !== 'GET') return route.continue()
      const response = await route.fetch()
      const body = await response.json()
      await route.fulfill({ response, json: { ...body, engine: 'hibiki', parser_config: { ...config, semantic_macros: { 一人称: 'first_person', 自分の呼び方: 'first_person' } } } })
    })
    for (const theme of ['light', 'dark']) {
      for (const width of [896, 1440]) {
        await page.setViewportSize({ width, height: 900 })
        await page.goto('/p/layout/settings/text-box')
        await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
        await expect(page.locator('[data-testid^="parser-block-"]')).toHaveCount(6)
        await expect(page.getByTestId('parser-block-semantic_macros').getByRole('textbox', { name: 'Tag 2' })).toHaveValue('自分の呼び方')
        expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), `page overflow at ${width}px in ${theme}`).toBeLessThanOrEqual(2)
        await page.getByRole('button', { name: '+ Add setting' }).click()
        const menu = page.getByRole('menu', { name: 'Add a parser setting' })
        await expect(menu).toBeVisible()
        const bounds = await menu.evaluate((el) => {
          const { left, right, top, bottom } = el.getBoundingClientRect()
          return { left, right, top, bottom, width: window.innerWidth, height: window.innerHeight }
        })
        expect(bounds.left, `menu left at ${width}px in ${theme}`).toBeGreaterThanOrEqual(0)
        expect(bounds.right, `menu right at ${width}px in ${theme}`).toBeLessThanOrEqual(bounds.width)
        expect(bounds.top, `menu top at ${width}px in ${theme}`).toBeGreaterThanOrEqual(0)
        expect(bounds.bottom, `menu bottom at ${width}px in ${theme}`).toBeLessThanOrEqual(bounds.height)
        await page.screenshot({ path: `/tmp/task4-parser-${theme}-${width}.png`, fullPage: true })
      }
    }
  })

  test('the CatSystem2 text box fits', async ({ page }) => {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    await page.route('**/api/projects/layout', async (route) => {
      if (route.request().method() !== 'GET') return route.continue()
      const response = await route.fetch()
      const body = await response.json()
      await route.fulfill({ response, json: { ...body, engine: 'catsystem2', parser_config: { ...body.parser_config, cs2_normal_chars: 68 } } })
    })
    for (const theme of ['light', 'dark']) {
      for (const width of [390, 896, 1440]) {
        await page.setViewportSize({ width, height: 900 })
        await page.goto('/p/layout/settings/text-box')
        await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
        await expect(page.getByRole('spinbutton', { name: 'Characters at normal size' })).toBeVisible()
        expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), `page overflow at ${width}px in ${theme}`).toBeLessThanOrEqual(2)
        // the settings pane inside main scrolls on its own, so wide content grows neither the document nor main
        const overflow = await page.getByRole('spinbutton', { name: 'Characters at normal size' }).evaluate((el) => {
          let most = 0
          for (let box = el.parentElement; box; box = box.parentElement) most = Math.max(most, box.scrollWidth - box.clientWidth)
          return most
        })
        expect(overflow, `overflow around the field at ${width}px in ${theme}`).toBeLessThanOrEqual(2)
      }
    }
    await page.unroute('**/api/projects/layout')
  })

  test('the rail is 208 px at 1440 and 56 px at 896; the Projects theme switch stays segmented at 1440', async ({ page }) => {
    await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    const rail = page.getByRole('navigation', { name: 'Project' })
    for (const [width, expected] of [[1440, 208], [896, 56]] as const) {
      await page.setViewportSize({ width, height: 900 })
      await page.goto('/p/layout/lines')
      await expect.poll(async () => (await rail.boundingBox())?.width).toBe(expected)
    }
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto('/')
    await expect(page.getByRole('group', { name: 'Theme' })).toBeVisible()
  })

  for (const theme of ['light', 'dark']) {
    test(`the collapsed rail gives Scripts its width in ${theme}`, async ({ page }) => {
      await page.addInitScript(() => { if (!sessionStorage.getItem('seeded')) { localStorage.removeItem('tsumugi.nav.collapsed'); sessionStorage.setItem('seeded', '1') } })
      await page.setViewportSize({ width: 1440, height: 900 })
      await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
      await page.route('**/api/settings/agy-usage*', route => route.fulfill({ json: {
        groups: [{ name: 'Gemini Models', limits: [{ name: 'Weekly Limit Remaining', remaining_percent: 50, resets_at: null }] }],
        checked_at: new Date().toISOString(), stale: false, error: null,
      } }))
      await page.goto('/p/layout/lines')
      await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
      const rail = page.getByRole('navigation', { name: 'Project' })
      const width = async () => (await rail.boundingBox())?.width
      await expect.poll(width).toBe(208)
      await page.getByRole('button', { name: 'Collapse sidebar' }).click()
      await expect.poll(width).toBe(56)
      await page.getByRole('complementary', { name: 'Scenes' }).getByRole('button', { name: /^scenario\/first\.ks/ }).click()
      await page.getByRole('region', { name: 'Lines' }).locator('[data-index="1"]').click()
      await expect(page.getByRole('complementary', { name: /^Line \d+$/ })).toBeVisible()
      expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(2)
      await page.screenshot({ path: `/tmp/nav-collapsed-${theme}.png` })
      await page.getByRole('button', { name: 'Usage', exact: true }).click()
      const panel = page.getByRole('dialog', { name: 'Usage' })
      await expect.poll(async () => (await panel.boundingBox())?.x).toBe(68)
      await panel.getByRole('button', { name: 'Close usage' }).click()
      await page.reload()
      await expect.poll(width).toBe(56)
      await expect(page.getByRole('button', { name: 'Expand sidebar' })).toBeVisible()
      await page.setViewportSize({ width: 1024, height: 900 })
      await expect(page.getByRole('button', { name: 'Expand sidebar' })).toBeHidden()
      await expect.poll(width).toBe(56)
      await page.setViewportSize({ width: 1440, height: 900 })
      await page.getByRole('button', { name: 'Expand sidebar' }).click()
      await expect.poll(width).toBe(208)
    })
  }

  test.describe('on a phone', () => {
    type Box = { x: number; y: number; width: number; height: number }
    const apart = (a: Box, b: Box) => a.y + a.height <= b.y || b.y + b.height <= a.y || a.x + a.width <= b.x || b.x + b.width <= a.x
    const session = async (page: import('@playwright/test').Page) => {
      await page.setViewportSize({ width: 390, height: 844 })
      await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
    }
    const cards = (page: import('@playwright/test').Page) => ({
      scenes: page.getByRole('complementary', { name: 'Scenes' }),
      lines: page.getByRole('region', { name: 'Lines' }),
      line: page.getByRole('complementary', { name: /^Line \d+$/ }),
    })
    const views = ['scenes', 'lines', 'line', 'search'] as const

    for (const theme of ['light', 'dark']) {
      for (const view of views) {
        test(`Scripts ${view} view fits at 390px in ${theme}`, async ({ page }) => {
          await session(page)
          await page.goto(view === 'search' ? '/p/layout/lines?q=%E6%88%A6' : '/p/layout/lines')
          await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
          const c = cards(page)
          if (view === 'lines' || view === 'line') await c.scenes.getByRole('button', { name: /^scenario\/first\.ks/ }).click()
          if (view === 'line') await c.lines.locator('[data-index="1"]').click()
          const shown = view === 'search' ? 'lines' : view
          await expect(c[shown]).toBeVisible()
          await page.waitForLoadState('networkidle')
          for (const other of ['scenes', 'lines', 'line'] as const) if (other !== shown) await expect(c[other]).toBeHidden()
          expect((await c[shown].boundingBox())!.width, 'the card spans the page').toBeGreaterThanOrEqual(390 - 2 * 16 - 1)
          expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), 'page overflow').toBeLessThanOrEqual(2)
          await expect(page.getByRole('heading', { name: 'Scripts' })).toBeVisible({ visible: view !== 'line' })
          if (view === 'line') {
            const [box, last] = [await c.line.boundingBox(), await c.line.locator('footer button').last().boundingBox()]
            expect(last!.x + last!.width, 'footer buttons inside the card').toBeLessThanOrEqual(box!.x + box!.width + 1)
          }
          expect(await sweep(page)).toEqual([])
        })
      }
    }

    for (const width of [360, 390]) {
      for (const theme of ['light', 'dark']) {
        for (const view of ['log', 'run'] as const) {
          test(`Pipeline ${view} view fits at ${width}px in ${theme}`, async ({ page }) => {
            await session(page)
            await page.setViewportSize({ width, height: 844 })
            await page.goto('/p/layout/pipeline')
            await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
            const switcher = page.getByRole('group', { name: 'Show' })
            if (view === 'run') await switcher.getByRole('button', { name: 'This run' }).click()
            await page.waitForLoadState('networkidle')
            await expect(page.getByRole('region', { name: 'Run status' })).toBeVisible()
            const shown = view === 'log' ? page.getByRole('region', { name: 'Live log', exact: true }) : page.getByRole('region', { name: 'Stages', exact: true })
            await expect(shown).toBeVisible()
            await expect(view === 'log' ? page.getByRole('region', { name: 'Stages', exact: true }) : page.getByRole('region', { name: 'Live log', exact: true })).toBeHidden()
            expect((await shown.boundingBox())!.width, 'the card spans the page').toBeGreaterThanOrEqual(width - 2 * 16 - 1)
            expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), 'page overflow').toBeLessThanOrEqual(2)
            if (view === 'log') {
              expect((await shown.boundingBox())!.height, 'the log card is tall enough to read').toBeGreaterThanOrEqual(200)
              const [card, bar] = [await shown.boundingBox(), await switcher.boundingBox()]
              expect(card!.y, 'the log sits below the switch').toBeGreaterThanOrEqual(bar!.y + bar!.height)
              expect(card!.y + card!.height, 'the log ends inside the viewport').toBeLessThanOrEqual(844)
            } else {
              const files = page.getByRole('region', { name: 'File list' })
              expect(await files.evaluate(el => el.scrollHeight - el.clientHeight), 'the file list does not scroll inside').toBeLessThanOrEqual(1)
            }
            expect(await sweep(page)).toEqual([])
          })
        }
      }
    }

    for (const width of [360, 390]) {
      for (const entry of PAGES) {
        test(`${entry.name} fits a ${width}px phone`, async ({ page }) => {
          await session(page)
          await page.setViewportSize({ width, height: 844 })
          await page.goto(entry.path)
          await page.waitForLoadState('networkidle')
          expect(await sweep(page)).toEqual([])
        })
      }
    }

    for (const { path, list, detail } of [
      { path: 'triage', list: 'Queue', detail: 'Line detail' },
      { path: 'spot-check', list: 'Queue', detail: 'Line detail' },
      { path: 'logs', list: 'Run list', detail: 'Run detail' },
    ]) {
      for (const width of [360, 390]) {
        test(`${path} shows the list or the detail, each at full width, on a ${width}px phone`, async ({ page }) => {
          await session(page)
          await page.setViewportSize({ width, height: 844 })
          await page.goto(`/p/layout/${path}`)
          const [rows, card] = [page.getByRole('region', { name: list, exact: true }), page.getByRole('region', { name: detail })]
          await expect(rows).toBeVisible()
          await expect(card).toBeHidden()
          expect((await rows.boundingBox())!.width, 'the list spans the page').toBeGreaterThanOrEqual(width - 2 * 16 - 3)
          await rows.getByRole('button').first().click()
          await expect(card).toBeVisible()
          await expect(rows).toBeHidden()
          await page.waitForLoadState('networkidle')
          const box = (await card.boundingBox())!
          expect(box.width, 'the detail spans the page').toBeGreaterThanOrEqual(width - 2 * 16 - 1)
          expect(box.y + box.height, 'the detail ends inside the screen').toBeLessThanOrEqual(844)
          expect(await sweep(page)).toEqual([])
          await page.getByRole('button', { name: 'Back to list' }).click()
          await expect(rows).toBeVisible()
          await expect(card).toBeHidden()
        })
      }
    }

    test('the assistant fills the screen under the top bar, its message box at the bottom', async ({ page }) => {
      await session(page)
      await page.goto('/p/layout/triage')
      await page.getByRole('button', { name: 'Open navigation' }).click()
      await page.getByRole('dialog', { name: 'Project navigation' }).getByRole('button', { name: 'Assistant' }).click()
      const panel = page.getByRole('dialog', { name: 'Assistant' })
      await expect(panel).toBeVisible()
      expect(await panel.boundingBox()).toEqual({ x: 0, y: 48, width: 390, height: 796 })
      const send = (await panel.getByRole('button', { name: 'Send' }).boundingBox())!
      expect(send.y + send.height, 'Send sits at the bottom').toBeGreaterThan(810)
      await page.getByRole('button', { name: 'Open navigation' }).click()
      await page.getByRole('dialog', { name: 'Project navigation' }).getByRole('link', { name: 'Logs' }).click()
      await expect(page).toHaveURL(/\/logs$/)
      await expect(panel, 'going to a page uncovers it').toBeHidden()
    })

    for (const width of [390, 740, 1440]) {
      test(`the Reference title stands ${width < 1440 ? 'above' : 'beside'} its buttons at ${width}px`, async ({ page }) => {
        await session(page)
        await page.setViewportSize({ width, height: 844 })
        await page.goto('/p/layout/reference')
        const header = page.locator('header', { has: page.getByRole('heading', { name: 'Reference', level: 1 }) })
        // A header too narrow for both puts the buttons under the title.
        if (width === 740) await header.evaluate((el) => { el.style.width = '400px' })
        const title = (await header.getByRole('heading').boundingBox())!
        const [first, last] = [(await header.getByRole('button').first().boundingBox())!, (await header.getByRole('button').last().boundingBox())!]
        if (width === 390) expect(last.y, 'the buttons wrap').toBeGreaterThan(first.y + 20)
        if (width < 1440) expect(title.y + title.height, 'the title stands above the buttons').toBeLessThanOrEqual(first.y)
        else expect(Math.abs(title.y + title.height / 2 - (first.y + first.height / 2)), 'title on the first button row').toBeLessThanOrEqual(1)
      })
    }

    for (const theme of ['light', 'dark']) {
      test(`Pausing and Stopping fit the Pipeline header in ${theme}`, async ({ page }) => {
        await session(page)
        let state: object = {}
        await page.route('**/api/projects/layout/jobs/latest', async (route) => {
          const response = await route.fetch()
          await route.fulfill({ response, json: { ...(await response.json()), started_at: '2026-12-23T01:00:00Z', finished_at: null, ...state } })
        })
        await page.route('**/api/projects/layout/jobs/*/stream*', (route) => route.fulfill({ status: 200, contentType: 'text/event-stream', body: '' }))
        for (const [name, job] of [['Pausing', { status: 'paused', pausing: true }], ['Stopping', { status: 'cancelled', pausing: false }]] as const) {
          state = job
          for (const width of [390, 896, 1440]) {
            await page.setViewportSize({ width, height: 844 })
            await page.goto('/p/layout/pipeline')
            await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
            await expect(page.getByRole('button', { name, exact: true })).toBeDisabled()
            await expect(page.getByRole('button', { name: 'Stop', exact: true })).toHaveCount(name === 'Pausing' ? 1 : 0)
            expect(await sweep(page)).toEqual([])
          }
        }
      })

      test(`the answer to Pause leaves Resume and Stop free in ${theme}`, async ({ page }) => {
        await session(page)
        let status = 'running'
        const live = async (route: Route) => {
          const latest = await page.request.get('/api/projects/layout/jobs/latest')
          await route.fulfill({ json: { ...(await latest.json()), status, pausing: false, started_at: '2026-12-23T01:00:00Z', finished_at: null } })
        }
        await page.route('**/api/projects/layout/jobs/latest', live)
        await page.route('**/api/projects/layout/jobs/*/pause', (route) => { status = 'paused'; return live(route) })
        await page.route('**/api/projects/layout/jobs/*/stream*', (route) => route.fulfill({ status: 200, contentType: 'text/event-stream', body: '' }))
        for (const width of [390, 740, 896, 1440]) {
          status = 'running'
          await page.setViewportSize({ width, height: 844 })
          await page.goto('/p/layout/pipeline')
          await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
          await page.getByRole('button', { name: 'Pause', exact: true }).click()
          const region = page.getByRole('region', { name: 'Notifications' })
          await expect(region.getByRole('status')).toHaveText('Pausing the run.')
          const toast = (await region.boundingBox())!
          for (const name of ['Resume', 'Stop']) {
            const box = (await page.getByRole('button', { name, exact: true }).boundingBox())!
            expect(apart(box, toast), `${name} at ${width}px`).toBe(true)
          }
        }
      })

      test(`the answer to a line's button leaves the way out of the line free in ${theme}`, async ({ page }) => {
        await session(page)
        // Answers with the line as it is, so nothing is written to the project the other checks read.
        const answer = async (route: Route, id: string) =>
          route.fulfill({ json: (await (await page.request.get(`/api/projects/layout/lines/${id}/detail`)).json()).line })
        await page.route(/\/api\/projects\/layout\/lines\/(\d+)$/, (route) => route.request().method() === 'PATCH' ? answer(route, /(\d+)$/.exec(route.request().url())![1]) : route.continue())
        await page.route(/\/api\/projects\/layout\/lines\/(\d+)\/retranslate$/, (route) => answer(route, /(\d+)\/retranslate$/.exec(route.request().url())![1]))
        const { items } = await (await page.request.get('/api/projects/layout/lines?limit=2')).json()
        const region = page.getByRole('region', { name: 'Notifications' })
        for (const width of [390, 740, 896, 1440]) {
          await page.setViewportSize({ width, height: 844 })
          await page.goto(`/p/layout/lines?line=${items[1].id}`)
          await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
          await page.getByRole('textbox', { name: 'English' }).fill('An edit')
          await page.getByRole('button', { name: 'Save', exact: true }).click()
          await expect(region.getByRole('status')).toHaveText('Line saved.')
          const close = page.getByRole('button', { name: width === 390 ? /^Back to / : 'Close line (Esc)' })
          expect(apart((await close.boundingBox())!, (await region.boundingBox())!), `Scripts at ${width}px`).toBe(true)

          if (width !== 390) continue // only a phone has a way back out of a Triage line
          await page.goto('/p/layout/triage')
          await page.getByRole('region', { name: 'Queue' }).getByRole('listitem').first().getByRole('button').click()
          await page.getByRole('button', { name: 'Re-translate' }).click()
          await expect(region.getByRole('status')).toHaveText(/^Line \d+ re-translated\.$/)
          const back = page.getByRole('button', { name: 'Back to list' })
          expect(apart((await back.boundingBox())!, (await region.boundingBox())!), 'Triage at 390px').toBe(true)
        }
      })

      /** The width of the rule under the popup's Whole game row. */
      const wholeGameRule = (dialog: Locator) =>
        dialog.locator('div.overflow-auto > div').filter({ hasText: 'Whole game' }).evaluate((el) => getComputedStyle(el).borderBottomWidth)

      test(`the Pipeline header with Resume and the popup of Run pipeline fit in ${theme}`, async ({ page }) => {
        await session(page)
        await page.route(/\/api\/projects\/layout$/, async (route) => {
          const response = await route.fetch()
          const project = await response.json()
          await route.fulfill({ response, json: { ...project, stage_runners: { ...project.stage_runners, review: 'fake', fluency: 'fake' } } })
        })
        // A stopped run shows Resume too, the widest the header gets.
        await page.route('**/api/projects/layout/jobs/latest', async (route) => {
          const response = await route.fetch()
          await route.fulfill({ response, json: { ...(await response.json()), status: 'cancelled', started_at: '2026-12-23T01:00:00Z', finished_at: '2026-12-23T02:14:12Z' } })
        })
        await page.route('**/api/projects/layout/pipeline/routes', (route) => route.fulfill({ json: runRoutesAnswer() }))
        for (const width of [360, 896, 1280, 1440]) {
          const at = `${width}px in ${theme}`
          await page.setViewportSize({ width, height: 844 })
          await page.goto('/p/layout/pipeline')
          await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
          const resume = page.getByRole('button', { name: 'Resume' })
          const run = page.getByRole('button', { name: 'Run pipeline' })
          for (const button of [resume, run]) await expect(button, at).toBeInViewport({ ratio: 1 })
          const [a, b] = [(await resume.boundingBox())!, (await run.boundingBox())!]
          expect([a.y, a.height], `Resume level with Run pipeline at ${at}`).toEqual([b.y, b.height])
          expect(await sweep(page), `header at ${at}`).toEqual([])
          if (width === 1280) continue // the popup is the same from 896 up

          await run.click()
          const dialog = page.getByRole('dialog', { name: 'Run pipeline' })
          const list = dialog.getByRole('region', { name: 'Routes' })
          await expect(list.getByRole('checkbox')).toHaveCount(23) // 22 routes with lines left and the scripts in none
          expect(await wholeGameRule(dialog), `a rule over the list at ${at}`).toBe('1px')
          if (width === 360) {
            const box = (await dialog.boundingBox())!
            for (const [got, want] of [[box.x, 0], [box.y, 0], [box.width, width], [box.height, 844]]) expect(Math.abs(got - want), `fills the phone at ${at}`).toBeLessThanOrEqual(1)
          }
          expect(await list.evaluate((el) => el.scrollHeight - el.clientHeight), `the list scrolls at ${at}`).toBeGreaterThan(0)
          const body = dialog.locator('div.overflow-auto')
          expect(await body.evaluate((el) => el.scrollHeight - el.clientHeight), `only the list scrolls at ${at}`).toBeLessThanOrEqual(1)
          const runButton = dialog.getByRole('button', { name: /^Run( |$)/ })
          const kept = [
            dialog.getByRole('checkbox', { name: 'Whole game' }), dialog.getByRole('checkbox', { name: 'Review accepted lines' }),
            dialog.getByRole('checkbox', { name: 'Polish accepted lines' }), dialog.getByRole('button', { name: 'Cancel' }), runButton,
          ]
          for (const end of [0, 100_000]) {
            await list.evaluate((el, top) => { el.scrollTop = top }, end)
            for (const control of kept) await expect(control, `${at}, list at ${end}`).toBeInViewport({ ratio: 1 })
          }
          expect(await sweep(page), `popup at ${at}`).toEqual([])

          // A route far down the list, that needs two others.
          await list.evaluate((el) => { el.scrollTop = 0 })
          const low = list.getByRole('checkbox', { name: 'Epilogue', exact: true })
          await expect(low).not.toBeInViewport()
          await low.scrollIntoViewIfNeeded()
          await low.click()
          await expect(low).toBeChecked()
          await expect(runButton).toHaveText('Run 3 routes')

          // The box and the number of a route that needs others sit on its name's line, with air above the name.
          const row = list.getByRole('listitem', { name: 'Epilogue', exact: true })
          const [ticker, name, figure, label] = await Promise.all([low, row.getByText('Epilogue', { exact: true }), row.getByText('2,500'), row.locator('label')].map(async (el) => (await el.boundingBox())!))
          const middle = (box: { y: number; height: number }) => box.y + box.height / 2
          expect(Math.abs(middle(ticker) - middle(name)), `box on the name's line at ${at}`).toBeLessThanOrEqual(2)
          expect(Math.abs(middle(figure) - middle(name)), `number on the name's line at ${at}`).toBeLessThanOrEqual(2)
          expect(name.y - label.y, `air above the name at ${at}`).toBeGreaterThanOrEqual(4)

          // The widest footer: every line of the game.
          for (const name of ['Review accepted lines', 'Polish accepted lines', 'Whole game']) await dialog.getByRole('checkbox', { name }).check()
          await expect(runButton).toHaveText('Run whole game')
          const count = dialog.locator('footer > span').first()
          await expect(count).toHaveText(/^\d,\d{3},\d{3} lines$/)
          expect((await count.boundingBox())!.height, `the count stays on one line at ${at}`).toBeLessThanOrEqual(24)
          for (const control of kept) await expect(control, `whole game at ${at}`).toBeInViewport({ ratio: 1 })
          expect(await sweep(page), `whole game at ${at}`).toEqual([])
          await page.keyboard.press('Escape') // never Run: other tests read this project
          await expect(dialog).toBeHidden()
        }
      })

      test(`the popup of a project without routes draws no rule under Whole game in ${theme}`, async ({ page }) => {
        await session(page)
        await page.route('**/api/projects/layout/pipeline/routes', (route) => route.fulfill({ json: { ...runRoutesAnswer(), routes: [], route_review: false } }))
        await page.goto('/p/layout/pipeline')
        await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
        await page.getByRole('button', { name: 'Run pipeline' }).click()
        const dialog = page.getByRole('dialog', { name: 'Run pipeline' })
        await expect(dialog.getByRole('button', { name: 'Run whole game' })).toBeEnabled()
        expect(await wholeGameRule(dialog)).toBe('0px')
        await page.keyboard.press('Escape')
      })
    }

    for (const { path, title, control } of [
      { path: '/', title: 'Projects', control: 'New project' },
      { path: '/p/layout/pipeline', title: 'Pipeline', control: 'Run pipeline' },
      { path: '/p/layout/triage', title: 'Triage', control: 'Re-check QC' },
      { path: '/p/layout/spot-check', title: 'Spot-check', control: 'Next sample' },
      { path: '/p/layout/lines', title: 'Scripts', control: 'Search' },
    ]) {
      test(`the ${title} title sits level with the control beside it, and on top on a phone`, async ({ page }) => {
        await session(page)
        for (const width of [390, 896, 1440]) {
          await page.setViewportSize({ width, height: 844 })
          await page.goto(path)
          const heading = page.getByRole('heading', { name: title, exact: true })
          const beside = control === 'Search' ? page.getByRole('searchbox').or(page.getByPlaceholder(/^Search all scenes/)).first() : page.getByRole(path === '/' ? 'link' : 'button', { name: control, exact: true })
          await expect(beside).toBeVisible()
          const [a, b] = [(await heading.boundingBox())!, (await beside.boundingBox())!]
          if (b.y >= a.y + a.height) expect(width, 'controls drop under the title only on a phone').toBe(390)
          else expect(Math.abs(a.y + a.height / 2 - (b.y + b.height / 2)), `level at ${width}px`).toBeLessThanOrEqual(1)
        }
      })
    }

    for (const theme of ['light', 'dark']) {
      for (const width of [360, 390]) {
        test(`Usage opens from the drawer and fits a ${width}px phone in ${theme}`, async ({ page }) => {
          await session(page)
          await page.setViewportSize({ width, height: 844 })
          const resets_at = new Date(Date.now() + 12 * 60 * 60_000).toISOString()
          const limits = ['Weekly Limit Remaining', 'Five Hour Limit Remaining'].map((name) => ({ name, remaining_percent: 100, resets_at }))
          const usage = (names: string[]) => ({ groups: names.map((name) => ({ name, limits })), checked_at: new Date().toISOString(), stale: false, error: null })
          await page.route('**/api/settings/agy-usage*', (route) => route.fulfill({ json: usage(['Gemini Models', 'Claude and GPT models', 'Gemini 4 Argon']) }))
          await page.route('**/api/settings/codex-usage*', (route) => route.fulfill({ json: usage(['Codex']) }))
          await page.goto('/p/layout/triage')
          await page.locator('html').evaluate((html, value) => { (html as HTMLElement).dataset.theme = value }, theme)
          await page.getByRole('button', { name: 'Open navigation' }).click()
          const drawer = page.getByRole('dialog', { name: 'Project navigation' })
          const control = drawer.getByRole('button', { name: 'Usage', exact: true })
          expect((await control.boundingBox())!.height, 'as tall as the other rows').toBe(40)
          await control.click()
          const panel = page.getByRole('dialog', { name: 'Usage' })
          await expect(panel.getByRole('cell', { name: '100%' })).toHaveCount(8)
          const box = (await panel.boundingBox())!
          expect([box.x, box.width]).toEqual([8, width - 16])
          expect(box.y).toBeGreaterThanOrEqual(8)
          expect(box.y + box.height).toBeLessThanOrEqual(844)
          expect(await sweep(page)).toEqual([])
          await panel.getByRole('button', { name: 'Close usage' }).click()
          await expect(panel).toBeHidden()
          await expect(drawer).toBeVisible()
        })
      }
    }

    test('a phone in landscape still shows rows in the lines card', async ({ page }) => {
      await page.setViewportSize({ width: 844, height: 390 })
      await page.request.post('/api/session', { headers: { origin: 'http://127.0.0.1:8765' }, data: { token: 'e2e-token' } })
      await page.goto('/p/layout/lines')
      const c = cards(page)
      await c.lines.locator('[data-index="1"]').click()
      await expect(c.line).toBeVisible()
      // The rows' own scroller must leave room for about two rows; the page scrolls to reach it.
      const scroller = c.lines.locator('[data-index="0"]').locator('xpath=../..')
      expect(await scroller.evaluate(el => el.clientHeight), 'room for rows').toBeGreaterThanOrEqual(128)
      expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), 'page overflow').toBeLessThanOrEqual(2)
    })

    test('a line open at phone width stays open when the window widens', async ({ page }) => {
      await session(page)
      await page.goto('/p/layout/lines')
      const c = cards(page)
      await c.scenes.getByRole('button', { name: /^scenario\/first\.ks/ }).click()
      await c.lines.locator('[data-index="1"]').click()
      const name = await c.line.getAttribute('aria-label')
      await page.setViewportSize({ width: 1440, height: 900 })
      await expect(c.lines).toBeVisible()
      await expect(c.scenes).toBeVisible()
      await expect(page.getByRole('complementary', { name: name! })).toBeVisible()
      await expect(c.lines.locator('[data-index="1"]')).toHaveAttribute('aria-current', 'true')
    })

    test('a drawer left open while the window widens stays usable', async ({ page }) => {
      await session(page)
      await page.goto('/p/layout/lines')
      await page.getByRole('button', { name: 'Open navigation' }).click()
      const drawer = page.getByRole('dialog', { name: 'Project navigation' })
      await expect(drawer).toBeVisible()
      await page.setViewportSize({ width: 1024, height: 844 })
      await expect(drawer).toBeVisible() // a modal that stopped drawing would leave the page ignoring every tap
      await drawer.getByRole('link', { name: 'Logs' }).click()
      await expect(page).toHaveURL(/\/p\/layout\/logs$/)
    })

    test('the navigation drawer closes when a page is chosen', async ({ page }) => {
      await session(page)
      await page.goto('/p/layout/lines')
      await page.getByRole('button', { name: 'Open navigation' }).click()
      const drawer = page.getByRole('dialog', { name: 'Project navigation' })
      await expect(drawer).toBeVisible()
      await drawer.getByRole('link', { name: 'Logs' }).click()
      await expect(page).toHaveURL(/\/p\/layout\/logs$/)
      await expect(drawer).toBeHidden()
    })

    for (const entry of PAGES.filter((p) => p.path.startsWith('/p/') && p.name !== 'lines')) {
      test(`${entry.name} shows the top bar, not the rail, at 390px`, async ({ page }) => {
        await session(page)
        await page.goto(entry.path)
        await expect(page.getByRole('button', { name: 'Open navigation' })).toBeVisible()
        await expect(page.getByRole('navigation', { name: 'Project' })).toBeHidden()
      })
    }
  })

})
