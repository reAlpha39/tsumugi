import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, Outlet, RouterProvider, useLocation } from 'react-router'
import * as api from '../services/api'
import { detail, line } from '../test/factories'
import { mockViewport } from '../test/viewport'
import type { FileOut, LineCounts, LineOut, LinesParams } from '../types'
import { AllLinesPage } from './AllLinesPage'
import { findToast, mountToaster } from '../test/toast'

const file = (id: number, relative_path: string, lines = 2): FileOut => ({
  id, relative_path, lines, by_status: { accepted: 1, drafted: 1 }, triage: 0,
})
const FILES = [file(2, 'b.ks'), file(1, 'a.ks')]
const counts = (overrides: Partial<LineCounts> = {}): LineCounts => ({
  total: 2, status: { drafted: 1, accepted: 1 }, qc: {}, agent: 0, files: {}, ...overrides,
})
const LINES: Record<number, LineOut[]> = {
  1: [line(10, { file_id: 1, file_path: 'a.ks', ordinal: 1, translation: 'One.' }), line(11, { file_id: 1, file_path: 'a.ks', ordinal: 2, translation: 'Two.' })],
  2: [line(20, { file_id: 2, file_path: 'b.ks', ordinal: 1, translation: 'Bee.' })],
}
const searchCounts = async (_s: string, params: { q?: string } = {}) => (params.q ? counts({ total: 3, files: { 1: 2, 2: 1 } }) : counts())

function Where() {
  return <output data-testid="where">{useLocation().search}</output>
}

beforeEach(() => {
  mockViewport(1000, 800, 64)
  vi.spyOn(api, 'getFiles').mockResolvedValue(FILES)
  vi.spyOn(api, 'getLineCounts').mockResolvedValue(counts())
  vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries: [] })
  vi.spyOn(api, 'getLines').mockImplementation(async (_slug, params: LinesParams = {}) => {
    const items = params.q
      ? [...LINES[1], ...LINES[2]].filter((l) => params.file_id === undefined || l.file_id === params.file_id)
      : LINES[params.file_id ?? 0] ?? []
    return { total: items.length, items }
  })
})

function renderPage(entry = '/') {
  // A data router, as in the app: the page blocks leaving with unsaved edits through useBlocker.
  const router = createMemoryRouter([{
    element: <Outlet context={{ refresh: () => {} }} />,
    children: [
      { path: '/', element: <><AllLinesPage slug="s" initialRect={{ width: 1000, height: 800 }} /><Where /><input aria-label="Outside the page" /></> },
      { path: '/other', element: <p>Other page</p> },
    ],
  }], { initialEntries: [entry] })
  return { ...render(<RouterProvider router={router} />), router }
}

const lastLinesCall = () => vi.mocked(api.getLines).mock.lastCall?.[1]
const row = (id: number) => screen.findByRole('button', { name: new RegExp(`\\(#${id}\\)$`) })
const card = () => screen.getByRole('complementary', { name: /^Line \d+$/ })
const noCard = () => expect(screen.queryByRole('complementary', { name: /^Line \d+$/ })).not.toBeInTheDocument()
const search = () => screen.getByRole('searchbox', { name: 'Search all scenes' })
const english = () => screen.getByRole('textbox', { name: 'English' })

test('opens on the first scene with its lines and counts', async () => {
  renderPage()
  await row(10)
  expect(lastLinesCall()).toMatchObject({ file_id: 1 })
  const lines = screen.getByRole('region', { name: 'Lines' })
  expect(within(lines).getByRole('heading', { name: 'a.ks' })).toBeInTheDocument()
  expect(screen.queryByText(/in 2 scenes\. /)).toBeNull()
  expect(within(lines).queryByText(/accepted, \d+ in Triage/)).toBeNull()
  expect(await within(lines).findByRole('button', { name: 'Drafted 1' })).toBeInTheDocument()
})

test('picking a scene updates the URL and the lines', async () => {
  renderPage()
  await row(10)
  await userEvent.click(screen.getByRole('button', { name: /^b\.ks/ }))
  await row(20)
  expect(lastLinesCall()).toMatchObject({ file_id: 2 })
  expect(screen.getByTestId('where')).toHaveTextContent('file=2')
})

test('a search lists matches from every scene and narrows by scene', async () => {
  vi.mocked(api.getLineCounts).mockImplementation(searchCounts)
  renderPage()
  await row(10)
  await userEvent.type(search(), 'e')
  await row(20)
  expect(lastLinesCall()).toMatchObject({ q: 'e' })
  expect(lastLinesCall()).not.toHaveProperty('file_id')
  expect(screen.getByRole('button', { name: /All matching scenes/ })).toBeInTheDocument()
  expect(await screen.findByText('3 lines in 2 scenes')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: /^b\.ks/ }))
  await waitFor(() => expect(lastLinesCall()).toMatchObject({ q: 'e', file_id: 2 }))
  expect(screen.getByRole('heading', { name: '"e" in b.ks' })).toBeInTheDocument()
})

test('#<id> search opens that line', async () => {
  vi.spyOn(api, 'getLineDetail').mockResolvedValue(detail(20, { line: LINES[2][0] }))
  renderPage()
  await row(10)
  await userEvent.type(search(), '#20')
  expect(await screen.findByRole('complementary', { name: 'Line 1' })).toBeInTheDocument()
  expect(api.getLineDetail).toHaveBeenCalledWith('s', 20)
  expect(screen.getByTestId('where')).toHaveTextContent('line=20')
})

test('?line=<id> opens the line in its scene', async () => {
  vi.spyOn(api, 'getLineDetail').mockResolvedValue(detail(20, { line: LINES[2][0], position: 0 }))
  renderPage('/?line=20')
  expect(await screen.findByRole('complementary', { name: 'Line 1' })).toBeInTheDocument()
  await waitFor(() => expect(lastLinesCall()).toMatchObject({ file_id: 2 }))
  expect(english()).toHaveValue('Bee.')
})

test('a link that is not a line number says so and looks nothing up', async () => {
  const lookup = vi.spyOn(api, 'getLineDetail')
  renderPage('/?line=abc')
  expect(await screen.findByRole('alert')).toHaveTextContent('"abc" is not a line number.')
  expect(lookup).not.toHaveBeenCalled()
})

test('a link to a line the server does not know says so', async () => {
  vi.spyOn(api, 'getLineDetail').mockRejectedValue(new api.ApiError(404, { detail: 'not found' }))
  renderPage('/?line=99')
  expect(await screen.findByRole('alert')).toHaveTextContent('Line #99 was not found.')
  await row(10)
})

test('a draft survives a scene change and comes back', async () => {
  renderPage()
  await userEvent.click(await row(10))
  fireEvent.change(english(), { target: { value: 'Draft one.' } })
  await userEvent.click(screen.getByRole('button', { name: /^b\.ks/ }))
  await row(20)
  noCard()
  await userEvent.click(screen.getByRole('button', { name: /^a\.ks/ }))
  await userEvent.click(await row(10))
  expect(english()).toHaveValue('Draft one.')
  expect(screen.getAllByText(/Unsaved edit/).length).toBeGreaterThan(0)
})

test('leaving Scripts with an unsaved edit asks first', async () => {
  const { router } = renderPage('/?file=1')
  await userEvent.click(await row(10))
  fireEvent.change(english(), { target: { value: 'Not saved yet.' } })
  await act(() => router.navigate('/other'))
  const prompt = screen.getByRole('alertdialog', { name: 'Discard unsaved changes?' })
  await userEvent.click(within(prompt).getByRole('button', { name: 'Stay' }))
  expect(english()).toHaveValue('Not saved yet.')
  await act(() => router.navigate('/other'))
  await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Discard' }))
  expect(await screen.findByText('Other page')).toBeInTheDocument()
})

test('leaving Scripts with nothing unsaved does not ask', async () => {
  const { router } = renderPage('/?file=1')
  await row(10)
  await act(() => router.navigate('/other'))
  expect(await screen.findByText('Other page')).toBeInTheDocument()
})

test('a link to a line in the open scene clears the chips so the line shows', async () => {
  vi.spyOn(api, 'getLineDetail').mockResolvedValue(detail(11, { line: LINES[1][1], position: 1 }))
  const { router } = renderPage('/?file=1')
  await userEvent.click(await screen.findByRole('button', { name: 'Drafted 1' }))
  await waitFor(() => expect(lastLinesCall()).toMatchObject({ file_id: 1, status: 'drafted' }))
  await act(() => router.navigate('/?file=1&line=11'))
  expect(await screen.findByRole('complementary', { name: 'Line 2' })).toBeInTheDocument()
  await waitFor(() => expect(lastLinesCall()).not.toHaveProperty('status'))
})

test('switching lines keeps the card on screen, with no frame without it', async () => {
  renderPage()
  await userEvent.click(await row(10))
  const shown = card()
  let removed = false
  const watch = new MutationObserver((records) => {
    if (records.some((r) => [...r.removedNodes].some((node) => node.contains(shown)))) removed = true
  })
  watch.observe(document.body, { childList: true, subtree: true })
  await userEvent.click(await row(11))
  await waitFor(() => expect(english()).toHaveValue('Two.'))
  watch.disconnect()
  expect(removed).toBe(false)
})

const deferred = <T,>() => {
  let resolve!: (value: T) => void
  let reject!: (reason: unknown) => void
  const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej })
  return { promise, resolve, reject }
}
type Page = { total: number; items: LineOut[] }
/** Reports whether the node was ever taken out of the document while the observer ran. */
const watchRemoval = (shown: Element) => {
  let removed = false
  const watch = new MutationObserver((records) => {
    if (records.some((r) => [...r.removedNodes].some((node) => node.contains(shown)))) removed = true
  })
  watch.observe(document.body, { childList: true, subtree: true })
  return { stop: () => { watch.disconnect(); return removed } }
}
const linesRegion = () => screen.getByRole('region', { name: 'Lines' })

test('picking a scene keeps the old scene, chips and counts on screen until the new ones arrive', async () => {
  renderPage('/?file=1')
  await row(10)
  await within(linesRegion()).findByRole('button', { name: 'Drafted 1' })
  const rows = deferred<Page>()
  const stats = deferred<LineCounts>()
  vi.mocked(api.getLines).mockReturnValueOnce(rows.promise)
  vi.mocked(api.getLineCounts).mockReturnValueOnce(stats.promise)
  const watch = watchRemoval(linesRegion())
  await userEvent.click(screen.getByRole('button', { name: /^b\.ks/ }))
  expect(await row(10)).toBeInTheDocument()
  expect(linesRegion().querySelectorAll('[aria-busy="true"]').length).toBe(2) // the rows and the chips, until theirs arrive
  expect(within(linesRegion()).getByRole('button', { name: 'Drafted 1' })).toBeInTheDocument()
  expect(within(linesRegion()).queryByText(/Loading/)).not.toBeInTheDocument()
  await act(async () => { rows.resolve({ total: 1, items: LINES[2] }); stats.resolve(counts({ total: 1, status: { accepted: 1 } })) })
  await row(20)
  expect(screen.queryByRole('button', { name: /\(#10\)$/ })).not.toBeInTheDocument()
  expect(await within(linesRegion()).findByRole('button', { name: 'Accepted 1' })).toBeInTheDocument()
  expect(watch.stop()).toBe(false) // the card was never taken out and put back
  expect(linesRegion().querySelector('[aria-busy="true"]')).toBeNull()
})

test('picking a status chip keeps the rows and the line count on screen until the filtered rows arrive', async () => {
  renderPage('/?file=1')
  await row(10)
  await within(linesRegion()).findByRole('button', { name: 'Drafted 1' })
  await screen.findByText('Showing 2 of 2 lines')
  const rows = deferred<Page>()
  vi.mocked(api.getLines).mockReturnValueOnce(rows.promise)
  await userEvent.click(within(linesRegion()).getByRole('button', { name: 'Drafted 1' }))
  expect(await row(10)).toBeInTheDocument()
  expect(await row(11)).toBeInTheDocument()
  expect(within(linesRegion()).queryByText(/Loading line count/)).not.toBeInTheDocument()
  expect(screen.getByText('Showing 2 of 2 lines')).toBeInTheDocument()
  await act(async () => rows.resolve({ total: 1, items: [LINES[1][0]] }))
  await waitFor(() => expect(screen.queryByRole('button', { name: /\(#11\)$/ })).not.toBeInTheDocument())
  expect(screen.getByText('Showing 1 of 2 lines')).toBeInTheDocument()
})

test('a new search keeps the previous matches in the scene list until its counts arrive', async () => {
  vi.mocked(api.getLineCounts).mockImplementation(async (_s, params: { q?: string } = {}) => {
    if (params.q === 'ex') return stats.promise
    return searchCounts('s', params)
  })
  const stats = deferred<LineCounts>()
  renderPage()
  await row(10)
  await userEvent.type(search(), 'e')
  expect(await screen.findByText('3 lines in 2 scenes')).toBeInTheDocument()
  await userEvent.type(search(), 'x')
  await waitFor(() => expect(screen.getByTestId('where')).toHaveTextContent('q=ex'))
  expect(screen.getByRole('button', { name: /All matching scenes/ })).toHaveTextContent('3')
  expect(screen.getByText('3 lines in 2 scenes')).toBeInTheDocument()
  expect(screen.queryByText('No lines match')).not.toBeInTheDocument()
  await act(async () => stats.resolve(counts({ total: 1, files: { 2: 1 } })))
  expect(await screen.findByText('1 line in 1 scene')).toBeInTheDocument()
})

test('a cleared search does not bring back the old matches on the next search', async () => {
  vi.mocked(api.getLineCounts).mockImplementation(async (_s, params: { q?: string } = {}) => {
    if (params.q === 'ex') return stats.promise
    return searchCounts('s', params)
  })
  const stats = deferred<LineCounts>()
  renderPage()
  await row(10)
  await userEvent.type(search(), 'e')
  expect(await screen.findByText('3 lines in 2 scenes')).toBeInTheDocument()
  fireEvent.keyDown(search(), { key: 'Escape' })
  await waitFor(() => expect(screen.getByTestId('where')).not.toHaveTextContent('q='))
  await userEvent.type(search(), 'ex')
  await waitFor(() => expect(screen.getByTestId('where')).toHaveTextContent('q=ex'))
  expect(screen.queryByText('3 lines in 2 scenes')).not.toBeInTheDocument()
})

test('browser Back to another line keeps the card on screen until that line is looked up', async () => {
  const lookup = deferred<ReturnType<typeof detail>>()
  vi.spyOn(api, 'getLineDetail').mockReturnValue(lookup.promise)
  const { router } = renderPage('/?file=1')
  await userEvent.click(await row(10))
  const shown = card()
  const watch = watchRemoval(shown)
  await act(() => router.navigate('/?file=1&line=11'))
  expect(card()).toBe(shown)
  expect(card()).toHaveAccessibleName('Line 1')
  await act(async () => lookup.resolve(detail(11, { line: LINES[1][1], position: 1 })))
  await waitFor(() => expect(card()).toHaveAccessibleName('Line 2'))
  expect(watch.stop()).toBe(false)
})

test('a line link whose lookup fails closes the card and says so', async () => {
  const lookup = deferred<ReturnType<typeof detail>>()
  vi.spyOn(api, 'getLineDetail').mockReturnValue(lookup.promise)
  const { router } = renderPage('/?file=1')
  await userEvent.click(await row(10))
  await act(() => router.navigate('/?file=1&line=99'))
  expect(card()).toHaveAccessibleName('Line 1')
  await act(async () => { lookup.reject(new api.ApiError(404, { detail: 'not found' })) })
  expect(await screen.findByRole('alert')).toHaveTextContent('Line #99 was not found.')
  noCard()
})

test('a URL that drops the line closes the card at once', async () => {
  vi.spyOn(api, 'getLineDetail').mockResolvedValue(detail(10, { line: LINES[1][0], position: 0 }))
  const { router } = renderPage('/?file=1&line=10')
  expect(await screen.findByRole('complementary', { name: 'Line 1' })).toBeInTheDocument()
  await act(() => router.navigate('/?file=1'))
  noCard()
})

test('clicking a scene while an orphan link is open leaves the scene it is in with one change of filters', async () => {
  const orphan = { ...LINES[1][1], status: 'orphaned' as const }
  vi.spyOn(api, 'getLineDetail').mockResolvedValue(detail(11, { line: orphan, position: 1 }))
  renderPage('/?file=1&line=11')
  await waitFor(() => expect(lastLinesCall()).toMatchObject({ file_id: 1, status: 'orphaned' }))
  const before = vi.mocked(api.getLines).mock.calls.length
  await userEvent.click(screen.getByRole('button', { name: /^b\.ks/ }))
  await row(20)
  const after = vi.mocked(api.getLines).mock.calls.slice(before).map(([, params]) => params)
  expect(after.length).toBeGreaterThan(0)
  expect(after.every((params) => params?.file_id === 2)).toBe(true)
})

test('Esc closes the card and focuses its row', async () => {
  renderPage()
  await userEvent.click(await row(11))
  expect(card()).toBeInTheDocument()
  fireEvent.keyDown(document.body, { key: 'Escape' })
  await waitFor(noCard)
  expect(await row(11)).toHaveFocus()
  expect(screen.getByTestId('where')).not.toHaveTextContent('line=')
})

test('Esc typed outside the page, such as in the assistant, leaves the card open', async () => {
  renderPage()
  await userEvent.click(await row(10))
  fireEvent.keyDown(screen.getByRole('textbox', { name: 'Outside the page' }), { key: 'Escape' })
  expect(card()).toBeInTheDocument()
})

test('Esc in the search box clears it and leaves the card open', async () => {
  renderPage()
  await userEvent.click(await row(10))
  await userEvent.type(search(), 'x')
  fireEvent.keyDown(search(), { key: 'Escape' })
  expect(search()).toHaveValue('')
  expect(card()).toBeInTheDocument()
})

test('Ctrl+Enter approves and opens the next visible line', async () => {
  vi.spyOn(api, 'approveLine').mockResolvedValue({ ...LINES[1][0], status: 'approved' })
  renderPage()
  await userEvent.click(await row(10))
  fireEvent.keyDown(english(), { key: 'Enter', ctrlKey: true })
  expect(await screen.findByRole('complementary', { name: 'Line 2' })).toBeInTheDocument()
  expect(api.approveLine).toHaveBeenCalledWith('s', 10)
  await waitFor(() => expect(screen.getByTestId('where')).toHaveTextContent('line=11'))
})

test('a save reads the chip counts again', async () => {
  vi.spyOn(api, 'approveLine').mockResolvedValue({ ...LINES[1][0], status: 'approved' })
  renderPage()
  await userEvent.click(await row(10))
  await waitFor(() => expect(api.getLineCounts).toHaveBeenCalled())
  const before = vi.mocked(api.getLineCounts).mock.calls.length
  await userEvent.click(within(card()).getByRole('button', { name: 'Approve' }))
  await waitFor(() => expect(vi.mocked(api.getLineCounts).mock.calls.length).toBeGreaterThan(before))
})

test('Ctrl+Enter on the last visible line approves and stays', async () => {
  vi.spyOn(api, 'approveLine').mockResolvedValue({ ...LINES[1][1], status: 'approved' })
  renderPage()
  await userEvent.click(await row(11))
  fireEvent.keyDown(english(), { key: 'Enter', ctrlKey: true })
  await waitFor(() => expect(screen.getByRole('button', { name: 'Approved' })).toBeDisabled())
  expect(card()).toHaveAccessibleName('Line 2')
})

test('narrowing away the open line closes the card', async () => {
  vi.mocked(api.getLineCounts).mockImplementation(searchCounts)
  renderPage()
  await row(10)
  await userEvent.type(search(), 'e')
  await screen.findByRole('button', { name: /All matching scenes/ })
  await userEvent.click(await row(10))
  expect(card()).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: /^b\.ks/ }))
  await waitFor(noCard)
})

test('the card Auto-fix runs through the grid and says a kept result in a toast', async () => {
  mountToaster()
  const warning = { rule: 'BOX_OVERFLOW', message: 'Wraps to 4 lines', severity: 'warning' as const }
  const target = { ...LINES[1][0], qc_status: 'warning' as const, qc_issues: [warning] }
  vi.mocked(api.getLines).mockResolvedValue({ total: 1, items: [target] })
  vi.spyOn(api, 'autofixLine').mockResolvedValue({ line: target, outcome: 'kept', note: 'Two shorter versions lost meaning.' })
  renderPage()
  await userEvent.click(await row(10))
  await userEvent.click(within(card()).getByRole('button', { name: 'Auto-fix' }))
  expect(await findToast()).toHaveTextContent('Auto-fix: Two shorter versions lost meaning.')
  expect(api.autofixLine).toHaveBeenCalledTimes(1)
})

describe('one card at a time on a phone', () => {
  const view = () => document.querySelector('[data-view]')?.getAttribute('data-view')

  test('the page starts on the scenes and picking a scene shows the lines view', async () => {
    renderPage()
    await row(10)
    expect(view()).toBe('scenes')
    await userEvent.click(screen.getByRole('button', { name: /^b\.ks/ }))
    expect(view()).toBe('lines')
    await userEvent.click(screen.getByRole('button', { name: 'Back to scenes' }))
    expect(view()).toBe('scenes')
  })

  test('opening a line shows the line view and back returns to lines', async () => {
    renderPage('/?file=1')
    expect(view()).toBe('lines')
    await userEvent.click(await row(10))
    expect(view()).toBe('line')
    await userEvent.click(within(card()).getByRole('button', { name: 'Back to a.ks' }))
    expect(view()).toBe('lines')
    noCard()
  })

  test('Esc on the line view returns to lines and keeps the draft', async () => {
    renderPage('/?file=1')
    await userEvent.click(await row(10))
    fireEvent.change(english(), { target: { value: 'Kept.' } })
    fireEvent.keyDown(english(), { key: 'Escape' })
    expect(view()).toBe('lines')
    await userEvent.click(await row(10))
    expect(english()).toHaveValue('Kept.')
  })

  test('the lines back link reads Matching scenes while searching, and the line back link Search results', async () => {
    vi.mocked(api.getLineCounts).mockImplementation(searchCounts)
    renderPage()
    await row(10)
    expect(screen.getByRole('button', { name: 'Back to scenes' })).toHaveTextContent('Scenes')
    await userEvent.type(search(), 'e')
    await screen.findByRole('button', { name: /All matching scenes/ })
    expect(view()).toBe('lines')
    expect(screen.getByRole('button', { name: 'Back to scenes' })).toHaveTextContent('Matching scenes')
    await userEvent.click(await row(20))
    expect(within(card()).getByRole('button', { name: 'Back to Search results' })).toBeInTheDocument()
  })

  test('a ?line= link starts on the line view and back goes to its scene', async () => {
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(detail(20, { line: LINES[2][0], position: 0 }))
    renderPage('/?line=20')
    await screen.findByRole('complementary', { name: 'Line 1' })
    expect(view()).toBe('line')
    await userEvent.click(within(card()).getByRole('button', { name: 'Back to b.ks' }))
    expect(view()).toBe('lines')
    expect(screen.getByRole('region', { name: 'Lines' })).toHaveTextContent('b.ks')
  })

  test('a line opened from the scenes view closes back to the lines', async () => {
    renderPage()
    await row(10)
    expect(view()).toBe('scenes')
    await userEvent.click(await row(10)) // jsdom applies no media query, so the row is reachable here
    expect(view()).toBe('line')
    await userEvent.click(within(card()).getByRole('button', { name: 'Back to a.ks' }))
    expect(view()).toBe('lines')
  })
})
