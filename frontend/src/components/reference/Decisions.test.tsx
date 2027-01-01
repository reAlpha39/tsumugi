import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, test, vi } from 'vitest'
import type { AddedGroup, AddedRow } from '../../types'
import { Decisions, type WaitingPart } from './Decisions'
import type { WaitingPage, WaitingRow } from './waitingRows'

type Props = Parameters<typeof Decisions>[0]

const waits = (n: number, prefix = '語'): WaitingRow[] =>
  Array.from({ length: n }, (_, i) => ({ id: `p${i + 1}`, item: `p${i + 1}`, japanese: `${prefix}${i + 1}`, english: 'word', why: 'Why.', pill: null }))
const part = (page: WaitingPage, rows: WaitingRow[] | null, over: Partial<WaitingPart> = {}): WaitingPart =>
  ({ page, count: rows?.length ?? 1, rows, hasFailed: false, ...over })
const addedRow = (id: number, page: AddedRow['page'], japanese = `加${id}`): AddedRow =>
  ({ id, page, item: `e${id}`, japanese, english: 'added', why: 'Added why.' })
const START = new Date(2025, 11, 28, 10, 20).toISOString()
const group = (id: number, rows: number | AddedRow[], over: Partial<AddedGroup> = {}): AddedGroup => ({
  job_id: id,
  kind: 'prepare',
  started_at: START,
  rows: typeof rows === 'number' ? Array.from({ length: rows }, (_, i) => addedRow(i + 1, 'glossary')) : rows,
  ...over,
})

const ui = (props: Partial<Props>) => (
  <MemoryRouter>
    <Decisions slug="s" waiting={[]} added={[]} hasAddedFailed={false} {...props} />
  </MemoryRouter>
)
function show(props: Partial<Props> = {}) {
  const view = render(ui(props))
  return { again: (next: Partial<Props>) => view.rerender(ui(next)) }
}

const HEADING = 'Added 28 Dec 2025 10:20'
const headings = () => screen.queryAllByRole('heading', { level: 3 }).map((h) => h.textContent)
const rowsOf = (heading: string) =>
  within(screen.getByRole('heading', { level: 3, name: heading }).closest('section')!).queryAllByRole('link')
const japanese = () => screen.queryAllByRole('link').map((a) => a.querySelector('[lang="ja"]')!.textContent)
const press = (name: string | RegExp) => userEvent.click(screen.getByRole('button', { name }))
const bars = () => document.querySelectorAll('.shown-late')
const alerts = () => screen.queryAllByRole('alert').map((a) => a.textContent)
const empty = () => screen.queryByText('No decisions yet.')

afterEach(() => vi.useRealTimers())

describe('long groups', () => {
  test('a group of 50 shows whole, one of 51 shows 50 and the rest on request', async () => {
    const { again } = show({ added: [group(1, 51)] })
    expect(rowsOf(HEADING)).toHaveLength(50)
    await press('Show all 51')
    expect(rowsOf(HEADING)).toHaveLength(51)
    again({ added: [group(1, 52)] }) // a later read
    expect(rowsOf(HEADING)).toHaveLength(52)
    again({ added: [group(1, 50)] })
    expect(screen.queryByRole('button', { name: /^Show all/ })).toBeNull()
  })

  test('"Show all" hands the focus to the first row it adds', async () => {
    show({ added: [group(1, 52)] })
    await press('Show all 52')
    expect(rowsOf(HEADING)[50]).toHaveFocus()
  })

  test('the 50 count the waiting rows of all pages together', async () => {
    show({ waiting: [part('glossary', waits(30)), part('audit', waits(30, '監'), { count: 1012 })] })
    expect(rowsOf('Waiting for you 1,042')).toHaveLength(50)
    await press('Show all 60')
    expect(rowsOf('Waiting for you 1,042')).toHaveLength(60)
  })

  test('the number of "Show all" has its thousands separator', () => {
    show({ waiting: [part('audit', waits(1012))] })
    expect(screen.getByRole('button', { name: 'Show all 1,012' })).toBeInTheDocument()
  })

  test('a group stays whole when a new run arrives on top and when the filter changes', async () => {
    const { again } = show({ added: [group(1, 51)] })
    await press('Show all 51')
    again({ added: [group(2, 51, { started_at: new Date(2025, 11, 29, 9, 0).toISOString() }), group(1, 51)] })
    expect(rowsOf(HEADING)).toHaveLength(51)
    expect(rowsOf('Added 29 Dec 2025 09:00')).toHaveLength(50)
    await press('Style guide')
    await press('All')
    expect(rowsOf(HEADING)).toHaveLength(51)
  })
})

test('a row is one link with the Japanese, the English, the reason and its pill', () => {
  show({ waiting: [part('glossary', [{ id: 'p1', item: 'p1', japanese: '灯守り', english: 'lamp keeper', why: 'Two renderings.', pill: { label: 'Flagged', tone: 'crimson' } }])] })
  const row = screen.getByRole('link', { name: '灯守り lamp keeper Two renderings. Flagged' })
  expect(row).toHaveAttribute('href', '/p/s/reference?tab=glossary&item=p1')
  expect(row).toHaveAttribute('data-layout-multiline')
  expect(within(row).getByText('灯守り')).toHaveAttribute('lang', 'ja')
  expect(within(row).getByText('Two renderings.')).toHaveAttribute('title', 'Two renderings.')
})

test('an item with &, # or a space arrives whole', () => {
  show({ added: [group(1, [{ ...addedRow(1, 'characters'), item: 'tA&B #1' }])] })
  const url = new URL(screen.getByRole('link').getAttribute('href')!, 'http://x')
  expect(Object.fromEntries(url.searchParams)).toEqual({ tab: 'characters', item: 'tA&B #1' })
})

test('the same id on two pages is two rows', () => {
  const error = vi.spyOn(console, 'error')
  show({ waiting: [part('glossary', waits(1)), part('characters', waits(1, '人'))] })
  expect(japanese()).toEqual(['語1', '人1'])
  expect(error).not.toHaveBeenCalled()
  error.mockRestore()
})

describe('headings', () => {
  test('a run of today and a term audit', () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date(2027, 0, 5, 12, 0))
    const today = new Date(2027, 0, 5, 10, 20).toISOString()
    show({ added: [group(2, 1, { started_at: today }), group(1, 1, { kind: 'audit', started_at: new Date(2027, 0, 2, 13, 40).toISOString() })] })
    expect(headings()).toEqual(['Added today 10:20', 'Added by the term audit 2 Jan 13:40'])
  })

  test('what waits stands on top, with the server\'s number and not the rows\'', () => {
    show({ waiting: [part('glossary', waits(2), { count: 12 })], added: [group(1, 1)] })
    expect(headings()).toEqual(['Waiting for you 12', HEADING])
  })
})

describe('the filter pills', () => {
  const waiting = [
    part('glossary', waits(1, '語'), { count: 2 }),
    part('characters', waits(1, '人'), { count: 3 }),
    part('style-guide', waits(1, '文'), { count: 4 }),
    part('audit', waits(1, '監'), { count: 5 }),
  ]
  const added = [
    group(2, [addedRow(1, 'glossary', '甲'), addedRow(2, 'characters', '乙'), addedRow(3, 'style-guide', '丙')]),
    group(1, [addedRow(4, 'glossary', '丁'), addedRow(5, 'characters', '戊')], { kind: 'audit' }),
  ]
  const run = HEADING
  const audit = 'Added by the term audit 28 Dec 2025 10:20'

  test.each([
    ['All', ['Waiting for you 14', run, audit], ['語1', '人1', '文1', '監1', '甲', '乙', '丙', '丁', '戊']],
    ['Glossary', ['Waiting for you 2', run, audit], ['語1', '甲', '丁']],
    ['Characters', ['Waiting for you 3', run, audit], ['人1', '乙', '戊']],
    ['Style guide', ['Waiting for you 4', run], ['文1', '丙']],
    ['Audit', ['Waiting for you 5', audit], ['監1', '丁', '戊']],
  ])('%s shows its rows and drops a group without one', async (label, expected, rows) => {
    show({ waiting, added })
    await press(label)
    expect(screen.getByRole('button', { name: label })).toHaveAttribute('aria-pressed', 'true')
    expect(headings()).toEqual(expected)
    expect(japanese()).toEqual(rows)
  })
})

test('changing the filter puts the list back to its top', async () => {
  show({ added: [group(1, 3)] })
  const list = screen.getByRole('region', { name: 'Decision list' })
  Object.defineProperty(list, 'scrollTop', { value: 300, writable: true }) // jsdom does not scroll
  await press('Glossary')
  expect(list.scrollTop).toBe(0)
})

test('an added row has the columns of a waiting row once one has a pill', () => {
  show({ waiting: [part('glossary', [{ ...waits(1)[0], pill: { label: 'Flagged', tone: 'crimson' } }])], added: [group(1, 1)] })
  const [waiting, added] = screen.getAllByRole('link')
  expect(added.className).toBe(waiting.className)
})

describe('loading and failing', () => {
  test('when what waits fails, what was added still stands under the notice', () => {
    show({ waiting: [part('glossary', null, { hasFailed: true })], added: [group(1, 1), group(2, 1)] })
    expect(alerts()).toEqual(['Could not load.'])
    expect(screen.getAllByRole('link')).toHaveLength(2)
    for (const row of screen.getAllByRole('link'))
      expect(screen.getByRole('alert').compareDocumentPosition(row)).toBe(Node.DOCUMENT_POSITION_FOLLOWING)
  })

  test('one notice and one set of bars however many parts fail or load, old rows staying', () => {
    show({
      waiting: [
        part('glossary', null),
        part('characters', null),
        part('style-guide', null, { hasFailed: true }),
        part('audit', waits(1), { hasFailed: true }),
      ],
    })
    expect(alerts()).toEqual(['Could not load.'])
    expect(bars()).toHaveLength(1)
    const follows = (a: Element, b: Element) => a.compareDocumentPosition(b) === Node.DOCUMENT_POSITION_FOLLOWING
    expect(follows(screen.getByRole('alert'), screen.getByRole('link'))).toBe(true)
    expect(follows(screen.getByRole('link'), bars()[0])).toBe(true)
    expect(empty()).toBeNull()
  })

  test('a waiting group that was read and has no row goes', () => {
    show({ waiting: [part('glossary', [], { count: 1 })] })
    expect(headings()).toEqual([])
    expect(empty()).toBeInTheDocument()
  })

  test('a filter that hides the only part still loading hides its bars', async () => {
    show({ waiting: [part('glossary', waits(1)), part('characters', null)] })
    expect(bars()).toHaveLength(1)
    await press('Glossary')
    expect(bars()).toHaveLength(0)
  })

  test('a failed read of what was added says so under what waits, and keeps old groups', () => {
    const { again } = show({ waiting: [part('glossary', waits(1))], added: null, hasAddedFailed: true })
    expect(alerts()).toEqual(['Could not load.'])
    expect(bars()).toHaveLength(0)
    expect(screen.getByRole('link').compareDocumentPosition(screen.getByRole('alert'))).toBe(Node.DOCUMENT_POSITION_FOLLOWING)
    again({ added: [group(1, 1)], hasAddedFailed: true })
    expect(alerts()).toEqual(['Could not load.'])
    expect(rowsOf(HEADING)).toHaveLength(1)
  })

  test.each([
    ['the counts', { waiting: null }],
    ['what was added', { added: null }],
    ['a part', { waiting: [part('glossary', null)] }],
  ])('while %s is read there are bars and no "No decisions yet."', (_, props) => {
    show(props)
    expect(bars()).toHaveLength(1)
    expect(empty()).toBeNull()
  })

  test('with nothing at all, and with a filter that finds nothing', async () => {
    const { again } = show()
    expect(empty()).toBeInTheDocument()
    again({ added: [group(1, 1)] })
    expect(empty()).toBeNull()
    await press('Audit')
    expect(empty()).toBeInTheDocument()
    expect(headings()).toEqual([])
  })

  test('a failure with nothing to show is not "No decisions yet."', () => {
    show({ added: null, hasAddedFailed: true })
    expect(empty()).toBeNull()
  })
})
