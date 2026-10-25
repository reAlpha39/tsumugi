import { render, screen } from '@testing-library/react'
import * as api from '../../services/api'
import type { HistoryEntry } from '../../types'
import { LineHistory } from './LineHistory'

function makeEntry(overrides: Partial<HistoryEntry> = {}): HistoryEntry {
  return {
    stage: 'draft',
    author: 'agy-gemini',
    action: 'translated',
    note: null,
    text: 'Some translation',
    created_at: new Date().toISOString(),
    ...overrides,
  }
}

describe('LineHistory', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  test('an entry shows Draft, agy-gemini, 2 days ago and its note; the first li has class border-indigo, the others border-rule', async () => {
    const twoDaysAgo = new Date(Date.now() - 2 * 86_400 * 1000).toISOString()
    const entries: HistoryEntry[] = [
      makeEntry({
        stage: 'draft',
        author: 'agy-gemini',
        note: 'Kept it simple',
        created_at: twoDaysAgo,
      }),
      makeEntry({
        stage: 'qc',
        author: 'rule',
        note: null,
        created_at: twoDaysAgo,
      }),
    ]

    vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries })

    render(<LineHistory slug="dc5" lineId={1} />)

    expect(await screen.findByText('Draft, agy-gemini, 2 days ago')).toBeInTheDocument()
    expect(screen.getByText('Kept it simple')).toBeInTheDocument()

    const items = screen.getAllByRole('listitem')
    expect(items).toHaveLength(2)
    expect(items[0]).toHaveClass('border-indigo')
    expect(items[1]).toHaveClass('border-rule')
  })

  test('diff: entries (newest first) with texts [[T0]]"Get out!" and [[T0]]"Get back!": the newest entry has a del element containing back!" and an ins element containing out!"; the oldest entry shows its text with no del or ins', async () => {
    const entries: HistoryEntry[] = [
      makeEntry({ text: '[[T0]]"Get out!"' }),
      makeEntry({ text: '[[T0]]"Get back!"' }),
    ]

    vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries })

    render(<LineHistory slug="dc5" lineId={1} />)

    const items = await screen.findAllByRole('listitem')
    expect(items).toHaveLength(2)

    const newest = items[0]
    const oldest = items[1]

    const del = newest.querySelector('del')
    const ins = newest.querySelector('ins')

    expect(del).not.toBeNull()
    expect(del).toHaveTextContent('back!"')
    expect(del).toHaveClass('text-crimson')

    expect(ins).not.toBeNull()
    expect(ins).toHaveTextContent('out!"')
    expect(ins).toHaveClass('text-moss', 'underline', 'underline-offset-2')

    expect(oldest.querySelector('del')).toBeNull()
    expect(oldest.querySelector('ins')).toBeNull()
    expect(oldest).toHaveTextContent('[[T0]]"Get back!"')
  })

  test('equal texts show plain text, no del or ins', async () => {
    const entries: HistoryEntry[] = [
      makeEntry({ text: 'Identical translation' }),
      makeEntry({ text: 'Identical translation' }),
    ]

    vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries })

    render(<LineHistory slug="dc5" lineId={1} />)

    const items = await screen.findAllByRole('listitem')
    expect(items).toHaveLength(2)

    expect(items[0].querySelector('del')).toBeNull()
    expect(items[0].querySelector('ins')).toBeNull()
    expect(items[1].querySelector('del')).toBeNull()
    expect(items[1].querySelector('ins')).toBeNull()
  })

  test('an entry with text: null, action: \'kept\', no note shows Kept as is and no note paragraph; flagged shows Flagged', async () => {
    const entries: HistoryEntry[] = [
      makeEntry({ text: null, action: 'kept', note: null }),
      makeEntry({ text: null, action: 'flagged', note: null }),
    ]

    vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries })

    render(<LineHistory slug="dc5" lineId={1} />)

    const items = await screen.findAllByRole('listitem')
    expect(items).toHaveLength(2)

    expect(items[0]).toHaveTextContent('Kept as is')
    // No note paragraph: the only paragraphs should be header and action label
    expect(items[0].querySelectorAll('p')).toHaveLength(2)

    expect(items[1]).toHaveTextContent('Flagged')
    expect(items[1].querySelectorAll('p')).toHaveLength(2)
  })

  test('text: \'\' after an older text shows that older text as del; with no older text it shows Translation cleared', async () => {
    const withOlder: HistoryEntry[] = [
      makeEntry({ text: '', action: 'cleared' }),
      makeEntry({ text: 'Old translation' }),
    ]

    vi.spyOn(api, 'getLineHistory').mockResolvedValueOnce({ entries: withOlder })

    const { rerender } = render(<LineHistory slug="dc5" lineId={1} />)

    const items = await screen.findAllByRole('listitem')
    const del = items[0].querySelector('del')
    expect(del).not.toBeNull()
    expect(del).toHaveTextContent('Old translation')

    const withoutOlder: HistoryEntry[] = [
      makeEntry({ text: '', action: 'cleared' }),
    ]

    vi.spyOn(api, 'getLineHistory').mockResolvedValueOnce({ entries: withoutOlder })

    rerender(<LineHistory slug="dc5" lineId={2} />)

    expect(await screen.findByText('Translation cleared')).toBeInTheDocument()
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
      entries: [makeEntry({ text: 'Line 2 unique text' })],
    })

    expect(await screen.findByText('Line 2 unique text')).toBeInTheDocument()

    // Resolve 1 later
    resolve1({
      entries: [makeEntry({ text: 'Line 1 stale text' })],
    })

    // Wait a tick to ensure no late state update overrides line 2
    await new Promise((r) => setTimeout(r, 20))

    expect(screen.queryByText('Line 1 stale text')).toBeNull()
    expect(screen.getByText('Line 2 unique text')).toBeInTheDocument()
  })

  test('60 entries render 60 listitems (Review Focus 3)', async () => {
    const entries: HistoryEntry[] = Array.from({ length: 60 }, (_, i) =>
      makeEntry({ text: `Version ${i}`, created_at: new Date(Date.now() - i * 1000).toISOString() }),
    )

    vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries })

    render(<LineHistory slug="dc5" lineId={1} />)

    const items = await screen.findAllByRole('listitem')
    expect(items).toHaveLength(60)
  })
})
