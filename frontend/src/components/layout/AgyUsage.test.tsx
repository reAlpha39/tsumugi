import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { OPEN_LINK_MESSAGE } from '../../services/session'
import { AgyUsage } from './AgyUsage'

const reset = '2026-11-14T00:44:00Z'
const snapshot = {
  groups: [
    { name: 'Gemini Models', limits: [
      { name: 'Weekly Limit Remaining', remaining_percent: 3, resets_at: reset },
      { name: 'Five Hour Limit Remaining', remaining_percent: 0, resets_at: '2026-11-13T12:00:00Z' },
    ] },
    { name: 'Claude and GPT models', limits: [
      { name: 'Weekly Limit Remaining', remaining_percent: 100, resets_at: reset },
      { name: 'Five Hour Limit Remaining', remaining_percent: 100, resets_at: reset },
    ] },
    { name: 'Gemini 4 Argon', limits: [{ name: 'Gemini 4 Argon Weekly Limit', remaining_percent: 81, resets_at: reset }] },
  ],
  checked_at: '2026-11-13T11:59:00Z', stale: false, error: null,
}
const smaller = {
  ...snapshot,
  groups: [{ name: 'Unfamiliar models', limits: [{ name: 'New daily allowance', remaining_percent: 11.5, resets_at: reset }] }],
}
let fetcher: ReturnType<typeof vi.fn>
let codexFetcher: ReturnType<typeof vi.fn>
const NO_CODEX = { groups: [], checked_at: null, stale: false, error: null, unset: true }
const codex = {
  groups: [{ name: 'Codex', limits: [{ name: 'Five-hour', remaining_percent: 40, resets_at: reset }, { name: 'Weekly', remaining_percent: 87.5, resets_at: reset }] }],
  checked_at: '2026-11-13T11:59:00Z', stale: false, error: null, unset: false,
}
const reply = (body: unknown) => Response.json(body)
const toggle = () => screen.getByRole('button', { name: 'Usage' })
const panel = () => screen.getByRole('dialog', { name: 'Usage' })
async function click(target: HTMLElement) {
  await act(async () => { fireEvent.click(target) })
}
async function open() { await click(toggle()) }
function deferred() {
  let resolve!: (response: Response) => void
  const promise = new Promise<Response>(done => { resolve = done })
  return { promise, resolve }
}

beforeEach(() => {
  vi.useFakeTimers()
  vi.setSystemTime(new Date('2026-11-13T12:00:00Z'))
  fetcher = vi.fn().mockImplementation(async () => reply(snapshot))
  codexFetcher = vi.fn().mockImplementation(async () => reply(NO_CODEX))
  // Codex reads go to their own mock, so the agy tests count and order agy reads only.
  vi.stubGlobal('fetch', (url: string, init: RequestInit) => (String(url).includes('codex-usage') ? codexFetcher : fetcher)(url, init))
})
afterEach(() => { vi.useRealTimers() })

test('reads only on open and manual Refresh, disabling Refresh while pending', async () => {
  render(<AgyUsage />)
  expect(fetcher).not.toHaveBeenCalled()
  expect(toggle()).toHaveAttribute('title', 'Usage')
  await open()
  expect(fetcher).toHaveBeenLastCalledWith('/api/settings/agy-usage', expect.objectContaining({ method: 'GET', credentials: 'same-origin' }))
  const pending = deferred()
  fetcher.mockReturnValueOnce(pending.promise)
  await click(within(panel()).getByRole('button', { name: 'Refresh' }))
  expect(fetcher).toHaveBeenLastCalledWith('/api/settings/agy-usage?refresh=true', expect.anything())
  expect(within(panel()).getByRole('button', { name: /Checking/ })).toBeDisabled()
  await act(async () => { pending.resolve(reply(snapshot)) })
  await act(async () => { vi.advanceTimersByTime(120_000) })
  expect(fetcher).toHaveBeenCalledTimes(2)
})

test('replaces all returned rows, removing absent groups and individual limits', async () => {
  render(<AgyUsage />)
  await open()
  expect(within(panel()).getAllByRole('cell', { name: /%$/ })).toHaveLength(5)
  expect(screen.getAllByText('Weekly')).toHaveLength(3)
  expect(screen.getAllByText('Five-hour')).toHaveLength(2)
  fetcher.mockResolvedValueOnce(reply({ ...snapshot, groups: [{ ...snapshot.groups[0], limits: [snapshot.groups[0].limits[0]] }] }))
  await click(within(panel()).getByRole('button', { name: 'Refresh' }))
  expect(screen.queryByText('Claude and GPT models')).not.toBeInTheDocument()
  expect(screen.queryByText('Five-hour')).not.toBeInTheDocument()
  expect(screen.queryByText('Gemini 4 Argon')).not.toBeInTheDocument()
  fetcher.mockResolvedValueOnce(reply(smaller))
  await click(within(panel()).getByRole('button', { name: 'Refresh' }))
  expect(screen.queryByText('Gemini Models')).not.toBeInTheDocument()
  expect(screen.getByText('Unfamiliar models')).toBeInTheDocument()
  expect(screen.getByText('New daily allowance')).toBeInTheDocument()
  expect(screen.getByText('11.5%')).toBeInTheDocument()
  expect(screen.queryByLabelText('Low quota')).not.toBeInTheDocument()
})

test('shows loading, then an initial unavailable response without invented rows', async () => {
  const pending = deferred()
  fetcher.mockReturnValueOnce(pending.promise)
  render(<AgyUsage />)
  await open()
  expect(within(panel()).getByRole('status')).toHaveTextContent(/Checking usage/)
  await act(async () => { pending.resolve(reply({ groups: [], checked_at: null, stale: false, error: 'AGY is not configured.' })) })
  expect(within(panel()).getByRole('alert')).toHaveTextContent('AGY is not configured.')
  expect(screen.queryByRole('table')).not.toBeInTheDocument()
  expect(screen.queryByLabelText('Low quota')).not.toBeInTheDocument()
})

test('initial transport failure has a safe unavailable message', async () => {
  fetcher.mockRejectedValueOnce(new TypeError('network failure'))
  render(<AgyUsage />)
  await open()
  expect(within(panel()).getByRole('alert')).toHaveTextContent('Unable to read AGY usage.')
  expect(screen.queryByRole('table')).not.toBeInTheDocument()
})

test('shows server stale data and its original checked timestamp', async () => {
  fetcher.mockResolvedValueOnce(reply({ ...snapshot, stale: true, error: 'AGY timed out.' }))
  render(<AgyUsage />)
  await open()
  expect(screen.getByText('Gemini Models')).toBeInTheDocument()
  expect(within(panel()).getByRole('alert')).toHaveTextContent(/Stale.*AGY timed out/)
  expect(within(panel()).getByText(/^Checked/)).toHaveAttribute('dateTime', snapshot.checked_at)
})

test('transport failure preserves the previous data and timestamp as stale', async () => {
  render(<AgyUsage />)
  await open()
  fetcher.mockRejectedValueOnce(new TypeError('network failure'))
  await click(within(panel()).getByRole('button', { name: 'Refresh' }))
  expect(screen.getByText('Gemini Models')).toBeInTheDocument()
  expect(within(panel()).getByRole('alert')).toHaveTextContent(/Stale.*Unable to read AGY usage/)
  expect(within(panel()).getByText(/^Checked/)).toHaveAttribute('dateTime', snapshot.checked_at)
})

test('an unavailable response after a server restart retains the last successful client snapshot as stale', async () => {
  render(<AgyUsage />)
  await open()
  fetcher.mockResolvedValueOnce(reply({ groups: [], checked_at: null, stale: false, error: 'AGY timed out.' }))
  await click(within(panel()).getByRole('button', { name: 'Refresh' }))
  expect(within(panel()).getAllByRole('cell', { name: /%$/ })).toHaveLength(5)
  expect(screen.getByText('Gemini Models')).toBeInTheDocument()
  expect(screen.getByText('0%')).toBeInTheDocument()
  expect(within(panel()).getByText(/^Checked/)).toHaveAttribute('dateTime', snapshot.checked_at)
  expect(within(panel()).getByRole('alert')).toHaveTextContent(/Stale.*AGY timed out/)
  fetcher.mockResolvedValueOnce(reply(smaller))
  await click(within(panel()).getByRole('button', { name: 'Refresh' }))
  expect(screen.queryByText('Gemini Models')).not.toBeInTheDocument()
  expect(screen.getByText('Unfamiliar models')).toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('401 clears cached quota and uses the existing session message', async () => {
  render(<AgyUsage />)
  await open()
  fetcher.mockResolvedValueOnce(new Response(null, { status: 401 }))
  await click(within(panel()).getByRole('button', { name: 'Refresh' }))
  expect(within(panel()).getByRole('alert')).toHaveTextContent(OPEN_LINK_MESSAGE)
  expect(screen.queryByText('Gemini Models')).not.toBeInTheDocument()
  expect(screen.queryByText(/^Checked/)).not.toBeInTheDocument()
  expect(screen.queryByLabelText('Low quota')).not.toBeInTheDocument()
})

test('0% is visible and the navigation control never aggregates percentages', async () => {
  render(<AgyUsage />)
  expect(screen.queryByLabelText('Low quota')).not.toBeInTheDocument()
  await open()
  expect(within(panel()).getByText('0%')).toBeInTheDocument()
  expect(toggle()).not.toHaveTextContent('%')
  expect(screen.getByLabelText('Low quota')).toBeInTheDocument()
})

test.each([[10, true], [10.1, false]])('low quota threshold at %s percent is %s', async (percent, low) => {
  fetcher.mockResolvedValueOnce(reply({ ...smaller, groups: [{ name: 'Group', limits: [{ name: 'Limit', remaining_percent: percent, resets_at: reset }] }] }))
  render(<AgyUsage />)
  await open()
  expect(screen.queryByLabelText('Low quota') !== null).toBe(low)
})

test('shows short reset durations and exact local hover timestamps, with passed resets as dash', async () => {
  render(<AgyUsage />)
  await open()
  expect(screen.getAllByText('12h 44m')).toHaveLength(4)
  expect(screen.getAllByText('12h 44m')[0]).toHaveAttribute('title', new Date(reset).toLocaleString())
  const zeroRow = screen.getByText('0%').closest('tr')!
  expect(within(zeroRow).getByText('-')).toHaveAttribute('title', new Date('2026-11-13T12:00:00Z').toLocaleString())
})

test('a limit with no reset time shows a dash with no timestamp', async () => {
  fetcher.mockResolvedValueOnce(reply({ ...smaller, groups: [{ name: 'Group', limits: [{ name: 'Limit', remaining_percent: 100, resets_at: null }] }] }))
  render(<AgyUsage />)
  await open()
  const dash = screen.getByText('-')
  expect(dash).not.toHaveAttribute('title')
  expect(screen.getByText('100%')).toBeInTheDocument()
})

test('a disabled limit reads Off, shows AGY\'s reason on hover and never counts as low', async () => {
  fetcher.mockResolvedValueOnce(reply({ ...smaller, groups: [{ name: 'Group', limits: [{ name: 'Limit', remaining_percent: null, resets_at: null, disabled: true, description: 'Weekly limit hit.' }] }] }))
  render(<AgyUsage />)
  await open()
  const row = within(panel()).getByText('Off').closest('tr')!
  expect(within(row).getByText('Limit')).toHaveAttribute('title', 'Weekly limit hit.')
  expect(screen.queryByLabelText('Low quota')).not.toBeInTheDocument()
})

test('a limit AGY gave no readable percent shows a dash', async () => {
  fetcher.mockResolvedValueOnce(reply({ ...smaller, groups: [{ name: 'Group', limits: [{ name: 'Odd limit', remaining_percent: null, resets_at: null, disabled: false, description: null }] }] }))
  render(<AgyUsage />)
  await open()
  const row = within(panel()).getByText('Odd limit').closest('tr')!
  expect(within(row).getAllByText('-')).toHaveLength(2)
  expect(within(row).getByText('Odd limit')).not.toHaveAttribute('title')
  expect(within(panel()).queryByText('Off')).not.toBeInTheDocument()
})

test('a near reset passes exactly on time without a read or changing its percent', async () => {
  fetcher.mockResolvedValueOnce(reply({ ...smaller, groups: [{ name: 'Group', limits: [{ name: 'Limit', remaining_percent: 7, resets_at: '2026-11-13T12:00:01Z' }] }] }))
  const { unmount } = render(<AgyUsage />)
  await open()
  expect(screen.getByText('1m')).toBeInTheDocument()
  await act(async () => { vi.advanceTimersByTime(1000) })
  expect(screen.getByText('-')).toBeInTheDocument()
  expect(screen.getByText('7%')).toBeInTheDocument()
  expect(fetcher).toHaveBeenCalledTimes(1)
  unmount()
  expect(vi.getTimerCount()).toBe(0)
})

test('updates durations each minute without polling and clears timers on close', async () => {
  render(<AgyUsage />)
  await open()
  await act(async () => { vi.advanceTimersByTime(60_000) })
  expect(screen.getAllByText('12h 43m')).toHaveLength(4)
  expect(fetcher).toHaveBeenCalledTimes(1)
  await click(toggle())
  await act(async () => { vi.advanceTimersByTime(0) }) // Flush jsdom's focus selectionchange event.
  expect(vi.getTimerCount()).toBe(0)
})

test('toggle, close, Escape and outside click close the panel, returning panel focus to its control', async () => {
  render(<><AgyUsage /><button>Outside</button></>)
  await open()
  expect(toggle()).toHaveAttribute('aria-expanded', 'true')
  await click(toggle())
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  await open()
  const close = screen.getByRole('button', { name: 'Close usage' })
  close.focus()
  await click(close)
  expect(toggle()).toHaveFocus()
  await open()
  screen.getByRole('button', { name: 'Refresh' }).focus()
  fireEvent.keyDown(document, { key: 'Escape' })
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  expect(toggle()).toHaveFocus()
  await open()
  await click(screen.getByRole('button', { name: 'Outside' }))
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
})

test('a superseded response cannot overwrite a new read after close and reopen', async () => {
  const old = deferred()
  fetcher.mockReturnValueOnce(old.promise).mockResolvedValueOnce(reply(smaller))
  render(<AgyUsage />)
  await open()
  await click(toggle())
  await open()
  expect(screen.getByText('Unfamiliar models')).toBeInTheDocument()
  await act(async () => { old.resolve(reply(snapshot)) })
  expect(screen.queryByText('Gemini Models')).not.toBeInTheDocument()
  expect(screen.getByText('Unfamiliar models')).toBeInTheDocument()
})

test('a delayed reply schedules the nearest reset from current time, rather than request start', async () => {
  const pending = deferred()
  fetcher.mockReturnValueOnce(pending.promise)
  render(<AgyUsage />)
  await open()
  await act(async () => { vi.advanceTimersByTime(500) })
  await act(async () => { pending.resolve(reply({ ...smaller, groups: [{ name: 'Group', limits: [{ name: 'Limit', remaining_percent: 7, resets_at: '2026-11-13T12:00:01Z' }] }] })) })
  expect(screen.getByText('1m')).toBeInTheDocument()
  await act(async () => { vi.advanceTimersByTime(500) })
  expect(screen.getByText('-')).toBeInTheDocument()
  expect(screen.getByText('7%')).toBeInTheDocument()
  expect(fetcher).toHaveBeenCalledTimes(1)
})


test('the panel shows agy groups, then a Codex heading with its groups', async () => {
  codexFetcher.mockResolvedValueOnce(reply(codex))
  render(<AgyUsage />)
  await open()
  const heading = within(panel()).getByRole('heading', { name: 'Codex' })
  const tables = within(panel()).getAllByRole('table')
  expect(tables).toHaveLength(2)
  expect(within(tables[0]).getByText('Gemini Models')).toBeInTheDocument()
  expect(within(tables[1]).getByText('87.5%')).toBeInTheDocument()
  expect(heading.compareDocumentPosition(tables[1]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
})

test('refresh reads both', async () => {
  render(<AgyUsage />)
  await open()
  await click(within(panel()).getByRole('button', { name: 'Refresh' }))
  expect(fetcher).toHaveBeenLastCalledWith('/api/settings/agy-usage?refresh=true', expect.anything())
  expect(codexFetcher).toHaveBeenLastCalledWith('/api/settings/codex-usage?refresh=true', expect.anything())
})

test('a Codex read error shows on the Codex part only', async () => {
  codexFetcher.mockResolvedValueOnce(reply({ ...NO_CODEX, unset: false, error: 'Codex usage check timed out' }))
  render(<AgyUsage />)
  await open()
  const alerts = within(panel()).getAllByRole('alert')
  expect(alerts).toHaveLength(1)
  expect(alerts[0]).toHaveTextContent('Codex usage check timed out')
  expect(within(panel()).getByRole('heading', { name: 'Codex' })).toBeInTheDocument()
  expect(within(panel()).getByText('Gemini Models')).toBeInTheDocument()
})

test('no Codex part when the Codex read reports no path', async () => {
  render(<AgyUsage />)
  await open()
  expect(within(panel()).queryByRole('heading', { name: 'Codex' })).toBeNull()
  expect(within(panel()).getAllByRole('table')).toHaveLength(1)
})


test('both parts carry their CLI heading, and the Codex group name is not repeated under it', async () => {
  codexFetcher.mockResolvedValueOnce(reply(codex))
  render(<AgyUsage />)
  await open()
  expect(within(panel()).getAllByRole('heading', { level: 3 }).map(h => h.textContent)).toEqual(['AGY', 'Codex'])
  expect(within(panel()).queryByRole('rowheader', { name: 'Codex' })).toBeNull()
  expect(within(panel()).queryAllByText('Codex')).toHaveLength(1)
})

test('no AGY part when the agy read reports no path', async () => {
  fetcher.mockResolvedValueOnce(reply(NO_CODEX))
  codexFetcher.mockResolvedValueOnce(reply(codex))
  render(<AgyUsage />)
  await open()
  expect(within(panel()).queryByRole('heading', { name: 'AGY' })).toBeNull()
  expect(within(panel()).queryByRole('alert')).toBeNull()
  expect(within(panel()).getAllByRole('table')).toHaveLength(1)
})

test('with no CLI path set at all, the panel says so instead of opening empty', async () => {
  fetcher.mockResolvedValueOnce(reply(NO_CODEX))
  codexFetcher.mockResolvedValueOnce(reply(NO_CODEX))
  render(<AgyUsage />)
  await open()
  expect(within(panel()).getByText('No CLI path set.')).toBeInTheDocument()
  expect(within(panel()).queryByRole('status')).toBeNull()
})

test('a Codex-only machine still shows when usage was checked', async () => {
  fetcher.mockResolvedValueOnce(reply(NO_CODEX))
  codexFetcher.mockResolvedValueOnce(reply({ ...codex, checked_at: '2026-11-13T11:58:00Z', stale: false, error: null }))
  render(<AgyUsage />)
  await open()
  expect(within(panel()).getByText(/^Checked/)).toHaveAttribute('dateTime', '2026-11-13T11:58:00Z')
})
