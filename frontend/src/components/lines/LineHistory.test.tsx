import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../../services/api'
import { historyEntry } from '../../test/factories'
import type { HistoryEntry } from '../../types'
import { historyKey, primeRead } from '../../services/primedReads'
import { LineHistory } from './LineHistory'

describe('LineHistory', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  test('another line keeps the old entries on screen, marked busy, until its own arrive', async () => {
    let answer!: (value: { entries: HistoryEntry[] }) => void
    vi.spyOn(api, 'getLineHistory')
      .mockResolvedValueOnce({ entries: [historyEntry({ id: '1', text: 'First line' })] })
      .mockReturnValueOnce(new Promise((resolve) => { answer = resolve }))
    const counts: number[] = []
    const { rerender } = render(<LineHistory slug="dc5" lineId={1} onCount={(n) => counts.push(n)} />)
    expect(await screen.findAllByRole('listitem')).toHaveLength(1)
    expect(screen.getByRole('list', { name: 'History' })).not.toHaveAttribute('aria-busy', 'true')
    rerender(<LineHistory slug="dc5" lineId={2} onCount={(n) => counts.push(n)} />)
    expect(screen.getByRole('list', { name: 'History' })).toHaveAttribute('aria-busy', 'true')
    expect(screen.getAllByRole('listitem')).toHaveLength(1)
    await act(async () => answer({ entries: [historyEntry({ id: '7', text: 'Second a' }), historyEntry({ id: '8', text: 'Second b' })] }))
    expect(screen.getAllByRole('listitem')).toHaveLength(2)
    expect(screen.getByRole('list', { name: 'History' })).not.toHaveAttribute('aria-busy', 'true')
    expect(counts).toEqual([1, 2])
  })

  test('the error of one line is not shown under the next line', async () => {
    let answer!: (value: { entries: HistoryEntry[] }) => void
    vi.spyOn(api, 'getLineHistory')
      .mockRejectedValueOnce(new Error('down'))
      .mockReturnValueOnce(new Promise((resolve) => { answer = resolve }))
    const { rerender } = render(<LineHistory slug="dc5" lineId={1} />)
    expect(await screen.findByText('Could not load the history.')).toBeInTheDocument()
    rerender(<LineHistory slug="dc5" lineId={2} />)
    expect(screen.queryByText('Could not load the history.')).not.toBeInTheDocument()
    await act(async () => answer({ entries: [historyEntry({ id: '7' })] }))
    expect(await screen.findAllByRole('listitem')).toHaveLength(1)
  })

  test('lists the entries in the order given, each with its title', async () => {
    const entries: HistoryEntry[] = [
      historyEntry({ id: '1', action: 'edited', text: 'Edit text' }),
      historyEntry({ id: '2', action: 'translated', text: 'Trans text' }),
      historyEntry({ id: '3', action: 'cleared', text: '' }),
    ]
    vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries })

    render(<LineHistory slug="dc5" lineId={1} />)

    const items = await screen.findAllByRole('listitem')
    expect(items).toHaveLength(3)
    expect(items[0]).toHaveTextContent(/^Edited/)
    expect(items[1]).toHaveTextContent(/^Translated/)
    expect(items[2]).toHaveTextContent(/^Cleared/)
  })

  test('Current is on the newest entry while the line has text; a line whose text is empty now has no Current', async () => {
    // 1) [kept (text null), draft 'A']: the newest entry, the check, has Current
    const entriesWithKept: HistoryEntry[] = [
      historyEntry({ id: '1', action: 'kept', text: null }),
      historyEntry({ id: '2', stage: 'draft', action: 'translated', text: 'A' }),
    ]
    vi.spyOn(api, 'getLineHistory').mockResolvedValueOnce({ entries: entriesWithKept })

    const { rerender } = render(<LineHistory slug="dc5" lineId={1} />)

    const items = await screen.findAllByRole('listitem')
    expect(items).toHaveLength(2)
    expect(within(items[0]).getByText('Current')).toBeInTheDocument()
    expect(within(items[1]).queryByText('Current')).toBeNull()

    // 2) [cleared '', draft 'A']: queryByText('Current') is null
    const entriesWithClear: HistoryEntry[] = [
      historyEntry({ id: '3', action: 'cleared', text: '' }),
      historyEntry({ id: '4', stage: 'draft', action: 'translated', text: 'A' }),
    ]
    vi.spyOn(api, 'getLineHistory').mockResolvedValueOnce({ entries: entriesWithClear })

    rerender(<LineHistory slug="dc5" lineId={2} />)

    await screen.findAllByRole('listitem')
    expect(screen.queryByText('Current')).toBeNull()
  })

  test('the newest entry is open and the others are collapsed', async () => {
    const entries: HistoryEntry[] = [
      historyEntry({ id: '1', note: 'n0', text: 'Text 0' }),
      historyEntry({ id: '2', note: 'n1', text: 'Text 1' }),
      historyEntry({ id: '3', note: 'n2', text: 'Text 2' }),
    ]
    vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries })

    render(<LineHistory slug="dc5" lineId={1} />)

    const buttons = await screen.findAllByRole('button')
    expect(buttons).toHaveLength(3)
    expect(buttons[0]).toHaveAttribute('aria-expanded', 'true')
    expect(buttons[1]).toHaveAttribute('aria-expanded', 'false')
    expect(buttons[2]).toHaveAttribute('aria-expanded', 'false')

    expect(screen.getByText('n0')).toBeInTheDocument()
    expect(screen.queryByText('n1')).toBeNull()
    expect(screen.queryByText('n2')).toBeNull()
  })

  test('a click opens a collapsed entry and closes an open one', async () => {
    const user = userEvent.setup()
    const entries: HistoryEntry[] = [
      historyEntry({ id: '1', note: 'Note 0' }),
      historyEntry({ id: '2', note: 'Note 1' }),
    ]
    vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries })

    render(<LineHistory slug="dc5" lineId={1} />)

    const buttons = await screen.findAllByRole('button')
    expect(buttons[0]).toHaveAttribute('aria-expanded', 'true')
    expect(buttons[1]).toHaveAttribute('aria-expanded', 'false')
    expect(screen.getByText('Note 0')).toBeInTheDocument()
    expect(screen.queryByText('Note 1')).toBeNull()

    // Open collapsed entry
    await user.click(buttons[1])
    expect(buttons[1]).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByText('Note 1')).toBeInTheDocument()

    // Close open entry
    await user.click(buttons[0])
    expect(buttons[0]).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByText('Note 0')).toBeNull()
  })

  test('Enter and Space toggle the header', async () => {
    const user = userEvent.setup()
    const entries: HistoryEntry[] = [
      historyEntry({ id: '1', note: 'Note 0' }),
      historyEntry({ id: '2', note: 'Note 1' }),
    ]
    vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries })

    render(<LineHistory slug="dc5" lineId={1} />)

    const buttons = await screen.findAllByRole('button')
    buttons[1].focus()
    expect(buttons[1]).toHaveAttribute('aria-expanded', 'false')

    await user.keyboard('{Enter}')
    expect(buttons[1]).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByText('Note 1')).toBeInTheDocument()

    await user.keyboard(' ')
    expect(buttons[1]).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByText('Note 1')).toBeNull()
  })

  test('the diff of an open entry', async () => {
    const user = userEvent.setup()
    const entries: HistoryEntry[] = [
      historyEntry({ id: '1', text: '[[T0]]"Get out!"' }),
      historyEntry({ id: '2', text: '[[T0]]"Get back!"' }),
    ]
    vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries })

    const { container } = render(<LineHistory slug="dc5" lineId={1} />)

    const items = await screen.findAllByRole('listitem')
    expect(items).toHaveLength(2)

    // First item is open
    const group0 = within(items[0]).getByRole('group', { name: 'Changes' })
    const markDel = group0.querySelector('mark.bg-del-strong')
    expect(markDel).not.toBeNull()
    expect(markDel).toHaveTextContent('back!"')

    const markAdd = group0.querySelector('mark.bg-add-strong')
    expect(markAdd).not.toBeNull()
    expect(markAdd).toHaveTextContent('out!"')

    expect(within(group0).getAllByText('[[T0]]')).toHaveLength(2)
    expect(within(items[0]).getByText('+1')).toBeInTheDocument()
    expect(within(items[0]).getByText('−1')).toBeInTheDocument()

    // No del or ins element anywhere
    expect(container.querySelectorAll('del')).toHaveLength(0)
    expect(container.querySelectorAll('ins')).toHaveLength(0)

    // Older item is collapsed (no group)
    expect(within(items[1]).queryByRole('group', { name: 'Changes' })).toBeNull()

    // Once opened, shows one + row [[T0]]"Get back!"
    const button1 = within(items[1]).getByRole('button')
    await user.click(button1)
    const group1 = within(items[1]).getByRole('group', { name: 'Changes' })
    expect(group1).toHaveTextContent('+')
    expect(group1).toHaveTextContent('[[T0]]"Get back!"')
  })

  test('a draft after a clear is compared with the draft before it (Review Focus 3)', async () => {
    const user = userEvent.setup()
    const entries: HistoryEntry[] = [
      historyEntry({ id: '1', stage: 'draft', action: 'translated', text: 'Get out!' }),
      historyEntry({ id: '2', stage: 'human', action: 'cleared', text: '' }),
      historyEntry({ id: '3', stage: 'draft', action: 'translated', text: 'Get back!' }),
    ]
    vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries })

    render(<LineHistory slug="dc5" lineId={1} />)

    const items = await screen.findAllByRole('listitem')
    expect(items).toHaveLength(3)

    // First item (open): group has a del row Get back!
    const group0 = within(items[0]).getByRole('group', { name: 'Changes' })
    expect(group0).toHaveTextContent('Get back!')

    // Cleared item (index 1), once opened, shows −1, no group and no No change
    const button1 = within(items[1]).getByRole('button')
    await user.click(button1)
    expect(within(items[1]).getByText('−1')).toBeInTheDocument()
    expect(within(items[1]).queryByRole('group', { name: 'Changes' })).toBeNull()
    expect(within(items[1]).queryByText('No change')).toBeNull()
  })

  test('an equal text shows No change and no diff (newest open) and a kept entry shows its note and that the text did not change', async () => {
    // Equal text
    const entriesEqual: HistoryEntry[] = [
      historyEntry({ id: '1', text: 'Identical' }),
      historyEntry({ id: '2', text: 'Identical' }),
    ]
    vi.spyOn(api, 'getLineHistory').mockResolvedValueOnce({ entries: entriesEqual })

    const { rerender } = render(<LineHistory slug="dc5" lineId={1} />)

    const items = await screen.findAllByRole('listitem')
    expect(within(items[0]).getByText('No change')).toBeInTheDocument()
    expect(within(items[0]).queryByRole('group', { name: 'Changes' })).toBeNull()

    // Kept entry shows its note and says the text did not change
    const entriesKept: HistoryEntry[] = [
      historyEntry({ id: '3', action: 'kept', text: null, note: 'Kept note only' }),
    ]
    vi.spyOn(api, 'getLineHistory').mockResolvedValueOnce({ entries: entriesKept })

    rerender(<LineHistory slug="dc5" lineId={2} />)

    expect(await screen.findByText('Kept note only')).toBeInTheDocument()
    const itemsKept = screen.getAllByRole('listitem')
    expect(within(itemsKept[0]).queryByRole('group', { name: 'Changes' })).toBeNull()
    expect(within(itemsKept[0]).queryByText('No change')).toBeNull()
    expect(within(itemsKept[0]).getByText('No change to the text')).toBeInTheDocument()
  })

  test('choices survive a refetch of the same line (Review Focus 1)', async () => {
    const user = userEvent.setup()
    const e1 = historyEntry({ id: 'e1', note: 'Note 1', text: 'Text 1' })
    const e0 = historyEntry({ id: 'e0', note: 'Note 0', text: 'Text 0' })
    const e2 = historyEntry({ id: 'e2', note: 'Note 2', text: 'Text 2' })

    const spy = vi.spyOn(api, 'getLineHistory').mockResolvedValueOnce({ entries: [e1, e0] })

    const { rerender } = render(<LineHistory slug="dc5" lineId={1} refresh={0} />)

    expect(await screen.findByText('Note 1')).toBeInTheDocument()
    const buttonsBefore = screen.getAllByRole('button')
    const headerE1 = buttonsBefore[0]
    const headerE0 = buttonsBefore[1]

    // User closes E1 and opens E0
    await user.click(headerE1)
    await user.click(headerE0)
    expect(headerE1).toHaveAttribute('aria-expanded', 'false')
    expect(headerE0).toHaveAttribute('aria-expanded', 'true')

    // Focuses E0's header
    headerE0.focus()
    expect(document.activeElement).toBe(headerE0)

    // Rerender with refresh={1} and [e2, e1, e0]
    spy.mockResolvedValueOnce({ entries: [e2, e1, e0] })
    rerender(<LineHistory slug="dc5" lineId={1} refresh={1} />)

    expect(await screen.findByText('Note 2')).toBeInTheDocument()

    const buttonsAfter = screen.getAllByRole('button')
    const newHeaderE2 = buttonsAfter[0]
    const newHeaderE1 = buttonsAfter[1]
    const newHeaderE0 = buttonsAfter[2]

    // E2 is open and the only one with Current
    expect(newHeaderE2).toHaveAttribute('aria-expanded', 'true')
    expect(within(newHeaderE2).getByText('Current')).toBeInTheDocument()
    expect(screen.getAllByText('Current')).toHaveLength(1)

    // E1 stays closed
    expect(newHeaderE1).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByText('Note 1')).toBeNull()

    // E0 stays open
    expect(newHeaderE0).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByText('Note 0')).toBeInTheDocument()

    // document.activeElement is still E0's header
    expect(document.activeElement).toBe(newHeaderE0)
  })

  test('with no choices the new newest opens and the old newest collapses', async () => {
    const e1 = historyEntry({ id: 'e1', note: 'Note 1', text: 'Text 1' })
    const e0 = historyEntry({ id: 'e0', note: 'Note 0', text: 'Text 0' })
    const e2 = historyEntry({ id: 'e2', note: 'Note 2', text: 'Text 2' })

    const spy = vi.spyOn(api, 'getLineHistory').mockResolvedValueOnce({ entries: [e1, e0] })

    const { rerender } = render(<LineHistory slug="dc5" lineId={1} refresh={0} />)

    expect(await screen.findByText('Note 1')).toBeInTheDocument()

    spy.mockResolvedValueOnce({ entries: [e2, e1, e0] })
    rerender(<LineHistory slug="dc5" lineId={1} refresh={1} />)

    expect(await screen.findByText('Note 2')).toBeInTheDocument()

    const buttons = screen.getAllByRole('button')
    expect(buttons[0]).toHaveAttribute('aria-expanded', 'true')
    expect(buttons[1]).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByText('Note 1')).toBeNull()
  })

  test('choices belong to their line', async () => {
    const user = userEvent.setup()
    const x1 = historyEntry({ id: 'x1', note: 'Note X1', text: 'Text X1' })
    const x0 = historyEntry({ id: 'x0', note: 'Note X0', text: 'Text X0' })

    const spy = vi.spyOn(api, 'getLineHistory').mockResolvedValueOnce({ entries: [x1, x0] })

    const { rerender } = render(<LineHistory slug="dc5" lineId={1} />)

    expect(await screen.findByText('Note X1')).toBeInTheDocument()
    const buttonsLine1 = screen.getAllByRole('button')

    // User opens x0
    await user.click(buttonsLine1[1])
    expect(buttonsLine1[1]).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByText('Note X0')).toBeInTheDocument()

    // Rerender with lineId={2}
    spy.mockResolvedValueOnce({ entries: [x1, x0] })
    rerender(<LineHistory slug="dc5" lineId={2} />)

    const buttonsLine2 = await screen.findAllByRole('button')
    expect(buttonsLine2[0]).toHaveAttribute('aria-expanded', 'true')
    expect(buttonsLine2[1]).toHaveAttribute('aria-expanded', 'false')
    expect(screen.getByText('Note X1')).toBeInTheDocument()
    expect(screen.queryByText('Note X0')).toBeNull()
  })

  test('an empty list shows No history yet; a rejected request shows Could not load the history.', async () => {
    vi.spyOn(api, 'getLineHistory').mockResolvedValueOnce({ entries: [] })

    const { rerender } = render(<LineHistory slug="dc5" lineId={1} />)

    expect(await screen.findByText('No history yet')).toBeInTheDocument()

    vi.spyOn(api, 'getLineHistory').mockRejectedValueOnce(new Error('Network error'))

    rerender(<LineHistory slug="dc5" lineId={2} />)

    expect(await screen.findByText('Could not load the history.')).toBeInTheDocument()
  })

  test('rerender with a new refresh value calls getLineHistory again for the same line', async () => {
    const spy = vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries: [] })

    const { rerender } = render(<LineHistory slug="dc5" lineId={42} refresh={0} />)
    expect(await screen.findByText('No history yet')).toBeInTheDocument()
    expect(spy).toHaveBeenCalledTimes(1)
    expect(spy).toHaveBeenCalledWith('dc5', 42)

    rerender(<LineHistory slug="dc5" lineId={42} refresh={1} />)
    expect(await screen.findByText('No history yet')).toBeInTheDocument()
    expect(spy).toHaveBeenCalledTimes(2)
    expect(spy).toHaveBeenLastCalledWith('dc5', 42)
  })

  test('out of order (Review Focus 1): render lineId 1, rerender with lineId 2, resolve the request for 2 first and then for 1; only line 2\'s entries are on screen', async () => {
    type Resolver = (value: { entries: HistoryEntry[] }) => void
    let resolve1!: Resolver
    let resolve2!: Resolver

    const p1 = new Promise<{ entries: HistoryEntry[] }>((res) => {
      resolve1 = res
    })
    const p2 = new Promise<{ entries: HistoryEntry[] }>((res) => {
      resolve2 = res
    })

    vi.spyOn(api, 'getLineHistory').mockImplementation((_slug, lineId) => {
      if (lineId === 1) return p1
      if (lineId === 2) return p2
      return Promise.resolve({ entries: [] })
    })

    const { rerender } = render(<LineHistory slug="dc5" lineId={1} />)

    rerender(<LineHistory slug="dc5" lineId={2} />)

    // Resolve 2 first
    resolve2({
      entries: [historyEntry({ id: '2', text: 'Line 2 unique text', note: 'Line 2 note' })],
    })

    expect(await screen.findByText('Line 2 note')).toBeInTheDocument()

    // Resolve 1 later
    resolve1({
      entries: [historyEntry({ id: '1', text: 'Line 1 stale text', note: 'Line 1 note' })],
    })

    // Wait a tick to ensure no late state update overrides line 2
    await new Promise((r) => setTimeout(r, 20))

    expect(screen.queryByText('Line 1 note')).toBeNull()
    expect(screen.getByText('Line 2 note')).toBeInTheDocument()
  })

  test('60 entries render 60 listitems and exactly one aria-expanded="true" header (Review Focus 3)', async () => {
    const entries: HistoryEntry[] = Array.from({ length: 60 }, (_, i) =>
      historyEntry({
        id: String(i + 1),
        text: `Version ${i}`,
        created_at: new Date(Date.now() - i * 1000).toISOString(),
      }),
    )

    vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries })

    render(<LineHistory slug="dc5" lineId={1} />)

    const items = await screen.findAllByRole('listitem')
    expect(items).toHaveLength(60)

    const expandedButtons = screen.getAllByRole('button', { expanded: true })
    expect(expandedButtons).toHaveLength(1)
  })
})

test('a refresh reads History again, never an early read primed before it', async () => {
  const get = vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries: [] })
  const { rerender } = render(<LineHistory slug="s" lineId={1} refresh={0} />)
  await screen.findByText('No history yet')
  const stale = vi.fn().mockResolvedValue({ entries: [] })
  primeRead(historyKey('s', 1), stale) // primed while this line was already on screen (j/k away and back)
  rerender(<LineHistory slug="s" lineId={1} refresh={1} />)
  await act(async () => undefined)
  expect(get).toHaveBeenCalledTimes(2)
})
