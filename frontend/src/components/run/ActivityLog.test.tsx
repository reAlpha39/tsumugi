import { useLayoutEffect } from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { ev } from '../../test/factories'
import { ActivityLog } from './ActivityLog'

test('decisions view hides verbose events and shows notes', async () => {
  const note = 'Invalid reply: no valid entry after one retry'
  const events = [
    ev({ id: 1, kind: 'chunk_sent', message: 'Chunk 1 of 1 sent: scenario/first.ks, lines 0 to 6, local (qwen)' }),
    ev({ id: 2, kind: 'failed', decision: true, message: `Lines #3 failed: ${note}`, data: { note } }),
  ]
  const { rerender } = render(<ActivityLog events={events} view="decisions" onViewChange={() => {}} />)
  expect(screen.queryByText(/Chunk 1 of 1 sent/)).toBeNull()
  expect(screen.getByText(`Lines #3 failed: ${note}`)).toBeInTheDocument()
  expect(screen.queryByText(note, { exact: true })).not.toBeInTheDocument()
  rerender(<ActivityLog events={events} view="verbose" onViewChange={() => {}} />)
  expect(screen.getByText(/Chunk 1 of 1 sent/)).toBeInTheDocument()
})

test('stage chip filters rows', async () => {
  const events = [ev({ id: 1, stage: 'draft', message: 'a' }), ev({ id: 2, stage: 'qc', message: 'b' })]
  render(<ActivityLog events={events} view="verbose" onViewChange={() => {}} />)
  await userEvent.click(screen.getByRole('button', { name: 'QC' }))
  expect(screen.queryByText('a')).toBeNull()
  expect(screen.getByText('b')).toBeInTheDocument()
})

test('Errors filters failures and shows newly appended failures', async () => {
  const first = [
    ev({ id: 1, kind: 'failed', stage: 'draft', message: 'draft failed' }),
    ev({ id: 2, kind: 'failed', stage: 'qc', message: 'qc failed' }),
    ev({ id: 3, kind: 'retry', message: 'retry' }),
  ]
  const { rerender } = render(<ActivityLog events={first} view="errors" onViewChange={() => {}} />)
  expect(screen.getByRole('button', { name: 'Errors', exact: true })).toBeInTheDocument()
  expect(screen.getByText('draft failed')).toBeInTheDocument()
  expect(screen.queryByText('retry')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'QC' }))
  expect(screen.queryByText('draft failed')).toBeNull()
  expect(screen.getByText('qc failed')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'All' }))
  rerender(<ActivityLog events={[...first, ev({ id: 4, kind: 'failed', message: 'new failure' })]} view="errors" onViewChange={() => {}} />)
  expect(screen.getByText('new failure')).toBeInTheDocument()
})

test('Verbose shows diagnostic details for failures', async () => {
  const event = ev({ kind: 'failed', data: { diagnostics: { attempts: [{ response: '{bad json}', reason: 'reply is not JSON' }] } } })
  render(<ActivityLog events={[event]} view="verbose" onViewChange={() => {}} />)
  await userEvent.click(screen.getByText('Error details'))
  expect(screen.getByText('{bad json}')).toBeInTheDocument()
  expect(screen.getByText('Rejection reason: reply is not JSON')).toBeInTheDocument()
})

test('Errors has a clear empty state', () => {
  render(<ActivityLog events={[]} view="errors" onViewChange={() => {}} />)
  expect(screen.getByText('No errors yet.')).toBeInTheDocument()
})

test('Errors links line ids and expands captured response diagnostics', async () => {
  const event = ev({
    kind: 'failed', message: 'Lines #3366 failed: invalid reply', line_ids: [3366],
    data: { diagnostics: { runner: 'runner-a', attempts: [
      { runner: 'runner-a', response: '{bad json}', reason: 'Invalid reply', line_ids: [3366] },
      { runner: 'fallback-runner', response: null, reason: 'No response' },
    ] } },
  })
  render(<MemoryRouter><ActivityLog events={[event]} view="errors" onViewChange={() => {}} slug="s" /></MemoryRouter>)
  expect(screen.getAllByRole('link', { name: 'Open line #3366' })[0]).toHaveAttribute('href', '/p/s/lines?line=3366')
  await userEvent.click(screen.getByText('Error details'))
  expect(screen.getByText('Runner: runner-a')).toBeInTheDocument()
  expect(screen.getByText('Runner: fallback-runner')).toBeInTheDocument()
  expect(screen.getByText('{bad json}')).toBeInTheDocument()
  expect(screen.getByText('Response unavailable.')).toBeInTheDocument()
  expect(screen.getAllByRole('link', { name: 'Open line #3366' })).toHaveLength(2)
})

test('Errors shows an existing failure detail when no diagnostic trace was captured', () => {
  const event = ev({ kind: 'failed', message: 'Line failed', data: { detail: 'Runner returned an empty reply' } })
  render(<ActivityLog events={[event]} view="errors" onViewChange={() => {}} />)
  expect(screen.getByText('Runner returned an empty reply')).toBeInTheDocument()
  expect(screen.queryByText('Error details')).toBeNull()
})

test('a failure with no attempt captured shows no error details', () => {
  const event = ev({ kind: 'failed', message: 'Run stopped: x', data: { diagnostics: { runner: null, attempts: [] } } })
  render(<ActivityLog events={[event]} view="errors" onViewChange={() => {}} />)
  expect(screen.queryByText('Error details')).toBeNull()
})

test('an attempt with no runner known has no runner line', async () => {
  const event = ev({ kind: 'failed', data: { diagnostics: { attempts: [{ title: 'Traceback', response: 'File "x.py"', reason: 'Internal error' }] } } })
  render(<ActivityLog events={[event]} view="errors" onViewChange={() => {}} />)
  await userEvent.click(screen.getByText('Error details'))
  expect(screen.getByText('File "x.py"')).toBeInTheDocument()
  expect(screen.queryByText(/Runner:/)).toBeNull()
})

test('attempts with their own title are headed by it', async () => {
  const event = ev({ kind: 'failed', data: { diagnostics: { runner: 'batchy', attempts: [
    { title: 'Chunk 3', runner: 'batchy', response: null, reason: '400: bad body' },
    { title: 'Chunk 4', runner: 'batchy', response: null, reason: 'No answer in the batch' },
  ] } } })
  render(<ActivityLog events={[event]} view="errors" onViewChange={() => {}} />)
  await userEvent.click(screen.getByText('Error details'))
  expect(screen.getByText('Chunk 3')).toBeInTheDocument()
  expect(screen.getByText('Chunk 4')).toBeInTheDocument()
  expect(screen.queryByText(/Retry response/)).toBeNull()
})

test('empty decisions view points to Verbose', () => {
  render(<ActivityLog events={[ev({ id: 1 })]} view="decisions" onViewChange={() => {}} />)
  expect(screen.getByText('No decisions yet. Switch to Verbose to see every step.')).toBeInTheDocument()
})

test('auto-scroll scrolls the log itself to the newest row until switched off, never the page', async () => {
  const intoView = vi.fn()
  Element.prototype.scrollIntoView = intoView // scrolls every scrollable ancestor, the page too
  Object.defineProperty(HTMLElement.prototype, 'scrollHeight', { configurable: true, value: 1000 })
  const { rerender } = render(<ActivityLog events={[ev({ id: 1 })]} view="verbose" onViewChange={() => {}} />)
  expect(log().scrollTop).toBe(1000)
  await userEvent.click(screen.getByRole('switch', { name: 'Auto-scroll' }))
  log().scrollTop = 0
  rerender(<ActivityLog events={[ev({ id: 1 }), ev({ id: 2 })]} view="verbose" onViewChange={() => {}} />)
  expect(log().scrollTop).toBe(0)
  expect(intoView).not.toHaveBeenCalled()
  delete (Element.prototype as Partial<Element>).scrollIntoView
  delete (HTMLElement.prototype as Partial<HTMLElement>).scrollHeight
})

test('a live run with no decisions still points to Verbose', () => {
  render(<ActivityLog events={[ev({ id: 1 })]} view="decisions" onViewChange={() => {}} running />)
  expect(screen.getByText('No decisions yet. Switch to Verbose to see every step.')).toBeInTheDocument()
  expect(screen.getByText('Waiting for reply')).toBeInTheDocument()
})

test('appending an event renders only the new row, times as HH:mm:ss', () => {
  const format = vi.spyOn(Intl.DateTimeFormat.prototype, 'format', 'get') // read once per row render
  const first = [ev({ id: 1 }), ev({ id: 2 })]
  const { rerender } = render(<ActivityLog events={first} view="verbose" onViewChange={() => {}} />)
  format.mockClear()
  rerender(<ActivityLog events={[...first, ev({ id: 3 })]} view="verbose" onViewChange={() => {}} />)
  expect(format).toHaveBeenCalledTimes(1)
  const time = new Date('2026-10-22T00:00:00Z').toLocaleTimeString('en-GB', { hour12: false })
  expect(screen.getAllByText(time)).toHaveLength(3)
})

test('a running job ends the log with Waiting for reply', () => {
  render(<ActivityLog events={[]} view="verbose" onViewChange={() => {}} running />)
  expect(screen.getByText('Waiting for reply')).toBeInTheDocument()
})

test('verbose view shows the detail under a failed event', () => {
  const event = ev({
    kind: 'failed',
    decision: true,
    message: 'Lines #3 failed: x',
    data: { note: 'x', detail: 'agy said: no' },
  })
  render(<ActivityLog events={[event]} view="verbose" onViewChange={() => {}} />)
  expect(screen.getByText('agy said: no')).toBeInTheDocument()
})

test('decisions view hides the detail', () => {
  const event = ev({
    kind: 'failed',
    decision: true,
    message: 'Lines #3 failed: x',
    data: { note: 'x', detail: 'agy said: no' },
  })
  render(<ActivityLog events={[event]} view="decisions" onViewChange={() => {}} />)
  expect(screen.queryByText('agy said: no')).toBeNull()
  expect(screen.getByText('Lines #3 failed: x')).toBeInTheDocument()
})

test('a failed event without a detail does not repeat its note', () => {
  const event = ev({
    kind: 'failed',
    decision: true,
    message: 'Lines #3 failed: x',
    data: { note: 'x' },
  })
  render(<ActivityLog events={[event]} view="verbose" onViewChange={() => {}} />)
  expect(screen.queryByText('x', { exact: true })).not.toBeInTheDocument()
  expect(screen.getByText('Lines #3 failed: x')).toBeInTheDocument()
})

test('detail on another kind of event is not shown', () => {
  const event = ev({
    kind: 'retry',
    decision: true,
    message: 'Retrying chunk 1',
    data: { note: 'retry note', detail: 'agy said: no' },
  })
  render(<ActivityLog events={[event]} view="verbose" onViewChange={() => {}} />)
  expect(screen.queryByText('agy said: no')).toBeNull()
})

const log = () => screen.getByRole('region', { name: 'Live log entries' })

test('the heading is Live log', () => {
  render(<ActivityLog events={[]} view="decisions" onViewChange={() => {}} />)
  expect(screen.getByRole('heading', { name: 'Live log' })).toBeInTheDocument()
  expect(screen.queryByText('What the agents are doing')).toBeNull()
})

test('only the entries scroll', () => {
  const events = [ev({ id: 1, message: 'First log line' })]
  render(<ActivityLog events={events} view="verbose" onViewChange={() => {}} />)
  const region = log()
  expect(region).toHaveAttribute('tabindex', '0')
  expect(region).toHaveTextContent('First log line')
  expect(region.contains(screen.getByRole('heading', { name: 'Live log' }))).toBe(false)
  expect(region.contains(screen.getByRole('button', { name: 'Verbose' }))).toBe(false)
  expect(region.contains(screen.getByRole('button', { name: 'All' }))).toBe(false)
  expect(region.contains(screen.getByRole('switch', { name: 'Auto-scroll' }))).toBe(false)
})

test('another view or stage opens at its newest row while Auto-scroll is on', async () => {
  const events = [ev({ id: 1, stage: 'draft', decision: true }), ev({ id: 2, stage: 'qc', decision: true })]
  const { rerender } = render(<ActivityLog events={events} view="decisions" onViewChange={() => {}} />)
  const region = log()
  Object.defineProperty(region, 'scrollHeight', { configurable: true, value: 1000 })
  rerender(<ActivityLog events={events} view="verbose" onViewChange={() => {}} />)
  expect(region.scrollTop).toBe(1000)
  region.scrollTop = 0
  await userEvent.click(screen.getByRole('button', { name: 'QC' }))
  expect(region.scrollTop).toBe(1000)
})

test('another view stays where it was scrolled while Auto-scroll is off', async () => {
  const events = [ev({ id: 1, decision: true })]
  const { rerender } = render(<ActivityLog events={events} view="decisions" onViewChange={() => {}} />)
  const region = log()
  Object.defineProperty(region, 'scrollHeight', { configurable: true, value: 1000 })
  await userEvent.click(screen.getByRole('switch', { name: 'Auto-scroll' }))
  region.scrollTop = 120
  rerender(<ActivityLog events={events} view="verbose" onViewChange={() => {}} />)
  expect(region.scrollTop).toBe(120)
})

test('a page refresh without new rows leaves the log where it is, so opened details stay in view', () => {
  const events = [ev({ id: 1 })]
  const { rerender } = render(<ActivityLog events={events} view="verbose" onViewChange={() => {}} running />)
  const region = log()
  Object.defineProperty(region, 'scrollHeight', { configurable: true, value: 1000 })
  region.scrollTop = 600
  rerender(<ActivityLog events={events} view="verbose" onViewChange={() => {}} running />)
  expect(region.scrollTop).toBe(600)
})

test('a log whose own height changes goes back to its newest row, only while Auto-scroll is on', async () => {
  let resized = () => {}
  const observed: Element[] = []
  vi.stubGlobal('ResizeObserver', class {
    constructor(callback: () => void) { resized = callback }
    observe(el: Element) { observed.push(el) }
    disconnect() { resized = () => {} }
  })
  render(<ActivityLog events={[ev({ id: 1 })]} view="verbose" onViewChange={() => {}} />)
  const region = log()
  expect(observed).toEqual([region]) // not its content: opening a row's details must not scroll
  Object.defineProperty(region, 'scrollHeight', { configurable: true, value: 1000 })
  resized()
  expect(region.scrollTop).toBe(1000)
  await userEvent.click(screen.getByRole('switch', { name: 'Auto-scroll' }))
  region.scrollTop = 120
  resized()
  expect(region.scrollTop).toBe(120)
})

test('the log follows new rows before the browser paints them', () => {
  // Later than that, the browser's own scroll event for rows dropped at the top reads as the owner scrolling up.
  const seen: number[] = []
  function Page({ count }: { count: number }) {
    useLayoutEffect(() => {
      seen.push(log().scrollTop)
    })
    return <ActivityLog events={Array.from({ length: count }, (_, i) => ev({ id: i + 1 }))} view="verbose" onViewChange={() => {}} />
  }
  const { rerender } = render(<Page count={1} />)
  Object.defineProperty(log(), 'scrollHeight', { configurable: true, value: 1000 })
  rerender(<Page count={2} />)
  expect(seen.at(-1)).toBe(1000)
})

test('scrolling up 40px keeps Auto-scroll on, 41px turns it off', () => {
  render(<ActivityLog events={[ev({ id: 1 })]} view="verbose" onViewChange={() => {}} />)
  const region = log()
  const scrolledTo = (d: number) => {
    Object.defineProperty(region, 'scrollHeight', { configurable: true, value: 1000 })
    Object.defineProperty(region, 'clientHeight', { configurable: true, value: 400 })
    region.scrollTop = 1000 - 400 - d
    fireEvent.scroll(region)
  }
  const toggle = screen.getByRole('switch', { name: 'Auto-scroll' })
  expect(toggle).toBeChecked()
  scrolledTo(40)
  expect(toggle).toBeChecked()
  scrolledTo(41)
  expect(toggle).not.toBeChecked()
})

test('scrolling back to the bottom turns Auto-scroll on again', () => {
  render(<ActivityLog events={[ev({ id: 1 })]} view="verbose" onViewChange={() => {}} />)
  const region = log()
  Object.defineProperty(region, 'scrollHeight', { configurable: true, value: 1000 })
  Object.defineProperty(region, 'clientHeight', { configurable: true, value: 400 })
  const toggle = screen.getByRole('switch', { name: 'Auto-scroll' })
  region.scrollTop = 600
  fireEvent.scroll(region)
  region.scrollTop = 100
  fireEvent.scroll(region)
  expect(toggle).not.toBeChecked()
  region.scrollTop = 550 // 50px short of the bottom
  fireEvent.scroll(region)
  expect(toggle).not.toBeChecked()
  region.scrollTop = 600
  fireEvent.scroll(region)
  expect(toggle).toBeChecked()
})

test('the log keeps no scroll anchor while following, so rows dropped at the top cannot scroll it up', async () => {
  render(<ActivityLog events={[ev({ id: 1 })]} view="verbose" onViewChange={() => {}} />)
  expect(log()).toHaveStyle({ overflowAnchor: 'none' })
  await userEvent.click(screen.getByRole('switch', { name: 'Auto-scroll' }))
  expect(log()).not.toHaveStyle({ overflowAnchor: 'none' })
})

test('rows arriving faster than the log follows them keep Auto-scroll on', () => {
  render(<ActivityLog events={[ev({ id: 1 })]} view="verbose" onViewChange={() => {}} />)
  const region = log()
  Object.defineProperty(region, 'clientHeight', { configurable: true, value: 400 })
  Object.defineProperty(region, 'scrollHeight', { configurable: true, value: 1000 })
  region.scrollTop = 600 // at the bottom
  fireEvent.scroll(region)
  Object.defineProperty(region, 'scrollHeight', { configurable: true, value: 2000 }) // a burst of rows, not yet followed
  fireEvent.scroll(region) // the scroll event of the previous jump lands now
  expect(screen.getByRole('switch', { name: 'Auto-scroll' })).toBeChecked()
})


test('with a slug, a line id of an event links to that line in Scripts', () => {
  const events = [ev({ id: 1, decision: true, message: 'Lines #3366 failed: boom', line_ids: [3366] })]
  render(
    <MemoryRouter>
      <ActivityLog events={events} view="decisions" onViewChange={() => {}} slug="s" />
    </MemoryRouter>,
  )
  expect(screen.getByRole('link', { name: 'Open line #3366' })).toHaveAttribute('href', '/p/s/lines?line=3366')
})

test('stage chips and Auto-scroll are separate wrapping items', () => {
  render(<ActivityLog events={[ev({ stage: 'draft' })]} view="verbose" onViewChange={() => {}} />)
  const chips = screen.getByRole('button', { name: 'All' }).parentElement!
  const follow = screen.getByText('Auto-scroll')
  expect(chips.parentElement).toBe(follow.parentElement)
  expect(chips.parentElement).toHaveClass('flex-wrap')
  expect(follow).toHaveClass('ml-auto')
  expect(screen.getByRole('region', { name: 'Live log entries' })).toHaveClass('@container')
})

test('on a phone the stage chips scroll sideways on their own row', () => {
  render(<ActivityLog events={[ev({ id: 1, stage: 'draft', message: 'a' })]} view="verbose" onViewChange={() => {}} />)
  const all = screen.getByRole('button', { name: 'All' })
  expect(all.parentElement).toHaveClass(
    'max-[720px]:order-last',
    'max-[720px]:w-full',
    'max-[720px]:flex-nowrap',
    'max-[720px]:overflow-x-auto',
  )
  for (const chip of [all, screen.getByRole('button', { name: 'Draft' })]) expect(chip).toHaveClass('shrink-0')
})

test("the Live log title stays as the section's label but is visually hidden on a phone", () => {
  render(<ActivityLog events={[]} view="verbose" onViewChange={() => {}} />)
  expect(screen.getByRole('region', { name: 'Live log' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Live log' })).toHaveClass('max-[720px]:sr-only')
})

test('showing the log again scrolls it to the newest row while Auto-scroll is on', () => {
  const events = [ev({ id: 1 })]
  const { rerender } = render(<ActivityLog events={events} view="verbose" onViewChange={() => {}} shown />)
  const region = log()
  Object.defineProperty(region, 'scrollHeight', { configurable: true, value: 500 })
  rerender(<ActivityLog events={events} view="verbose" onViewChange={() => {}} shown={false} />)
  region.scrollTop = 0
  rerender(<ActivityLog events={events} view="verbose" onViewChange={() => {}} shown />)
  expect(region.scrollTop).toBe(500)
})

test('showing the log again restores where it was scrolled while Auto-scroll is off', () => {
  const events = [ev({ id: 1 })]
  const { rerender } = render(<ActivityLog events={events} view="verbose" onViewChange={() => {}} shown />)
  const region = log()
  Object.defineProperty(region, 'scrollHeight', { configurable: true, value: 1000 })
  Object.defineProperty(region, 'clientHeight', { configurable: true, value: 400 })
  region.scrollTop = 600
  fireEvent.scroll(region)
  region.scrollTop = 120 // up from the bottom: Auto-scroll turns off
  fireEvent.scroll(region)
  expect(screen.getByRole('switch', { name: 'Auto-scroll' })).not.toBeChecked()
  rerender(<ActivityLog events={events} view="verbose" onViewChange={() => {}} shown={false} />)
  region.scrollTop = 0 // display:none drops the offset
  rerender(<ActivityLog events={events} view="verbose" onViewChange={() => {}} shown />)
  expect(region.scrollTop).toBe(120)
})
