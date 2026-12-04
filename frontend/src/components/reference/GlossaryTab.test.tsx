import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import type { AuditOut, EntryFlag, GlossaryOut, GlossaryProposal, LinesPage, PendingForm, ProposalsOut } from '../../types'
import { flag, listed, pendingForm } from './entryFixtures'
import { GlossaryTab } from './GlossaryTab'

const entry = (id: number, source: string, target: string): GlossaryOut => ({
  id, source_term: source, target_term: target, category: 'concept', notes: '', kind: 'fixed', forms: [], note_count: 0,
})
const proposal = (id: number, key: string, english: string): GlossaryProposal => ({
  id, kind: 'glossary', key, status: 'pending', note: null, samples: [], created_at: '2026-12-01T00:00:00Z', decided_at: null,
  payload: {
    english, category: 'concept', entry_note: '', kind: 'fixed', marker: '',
    evidence: { form_lines: 0, term_lines: 0 }, sample_line_ids: [],
  },
})
const proposalsOut = (items: GlossaryProposal[]) => ({ items }) as unknown as ProposalsOut
const auditOut = { items: [] } as unknown as AuditOut

function mockApi(entries: GlossaryOut[], proposals: GlossaryProposal[], forms: PendingForm[] = [], flags: EntryFlag[] = []) {
  const getGlossary = vi.spyOn(api, 'getGlossary').mockResolvedValue(entries)
  vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut(proposals))
  vi.spyOn(api, 'getPendingForms').mockResolvedValue(forms)
  vi.spyOn(api, 'getEntryFlags').mockResolvedValue(flags)
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 0, items: [] } as unknown as LinesPage)
  vi.spyOn(api, 'getLineDetail').mockRejectedValue(new Error('none'))
  vi.spyOn(api, 'getAudit').mockResolvedValue(auditOut)
  return getGlossary
}

function Harness() {
  const [key, setKey] = useState(0)
  return (
    <>
      <button onClick={() => setKey((k) => k + 1)}>reload</button>
      <GlossaryTab slug="s" reloadKey={key} onChanged={() => {}} onDirtyChange={() => {}} />
    </>
  )
}
function renderTab(entry = '/p/s/reference') {
  const router = createMemoryRouter([{ path: '/p/:slug/reference', element: <Harness /> }], { initialEntries: [entry] })
  render(<RouterProvider router={router} />)
  return router
}

beforeEach(() => vi.restoreAllMocks())
afterEach(() => vi.useRealTimers())

test('GlossaryTab shows the first waiting row without writing it to the URL', async () => {
  mockApi([entry(1, 'カフェ', 'cafe')], [proposal(5, '常連さん', 'regular')])
  const router = renderTab()
  const row = await screen.findByRole('button', { name: /常連さん/ })
  expect(row).toHaveAttribute('aria-current', 'true')
  expect(router.state.location.search).toBe('')
})

test('with no waiting row the first live row is shown; ?item= wins; a row click writes the item', async () => {
  mockApi([entry(1, 'カフェ', 'cafe'), entry(2, '叔母さん', 'aunt')], [])
  const router = renderTab()
  expect(await screen.findByRole('button', { name: /叔母さん/ })).toHaveAttribute('aria-current', 'true')
  await userEvent.click(screen.getByRole('button', { name: /カフェ/ }))
  expect(router.state.location.search).toBe('?item=e1')
  expect(screen.getByRole('button', { name: /カフェ/ })).toHaveAttribute('aria-current', 'true')
})

test('a missing or unknown filter reads as All, and a known one applies', async () => {
  mockApi([entry(1, 'カフェ', 'cafe')], [proposal(5, '常連さん', 'regular')])
  renderTab('/p/s/reference?filter=bogus')
  expect(await screen.findByRole('button', { name: /常連さん/ })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'All' })).toHaveAttribute('aria-pressed', 'true')
})

test('the Waiting filter from the URL leaves the live group out', async () => {
  mockApi([entry(1, 'カフェ', 'cafe')], [proposal(5, '常連さん', 'regular')])
  renderTab('/p/s/reference?filter=waiting')
  await screen.findByRole('button', { name: /常連さん/ })
  expect(screen.queryByRole('button', { name: /カフェ/ })).not.toBeInTheDocument()
})

test('the search query narrows the rows and is not written to the URL', async () => {
  mockApi([entry(1, 'カフェ', 'cafe')], [proposal(5, '常連さん', 'regular')])
  const router = renderTab()
  await screen.findByRole('button', { name: /常連さん/ })
  await userEvent.type(screen.getByPlaceholderText('Search Japanese or English'), 'cafe')
  expect(screen.queryByRole('button', { name: /常連さん/ })).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: /カフェ/ })).toBeInTheDocument()
  expect(router.state.location.search).toBe('')
})

test('GlossaryTab marks rows that arrive on a re-read, not on the first load', async () => {
  vi.useFakeTimers()
  mockApi([entry(1, 'カフェ', 'cafe')], [])
  renderTab()
  await act(() => vi.advanceTimersByTimeAsync(0))
  expect(screen.getByRole('button', { name: /カフェ/ })).not.toHaveClass('ref-arrived')
  vi.mocked(api.getGlossary).mockResolvedValue([entry(1, 'カフェ', 'cafe'), entry(2, '叔母さん', 'aunt')])
  await act(async () => screen.getByText('reload').click())
  await act(() => vi.advanceTimersByTimeAsync(0))
  expect(screen.getByRole('button', { name: /叔母さん/ })).toHaveClass('ref-arrived')
  expect(screen.getByRole('button', { name: /カフェ/ })).not.toHaveClass('ref-arrived')
  await act(() => vi.advanceTimersByTimeAsync(1400))
  expect(screen.getByRole('button', { name: /叔母さん/ })).not.toHaveClass('ref-arrived')
})

test('a failed re-read keeps the rows and offers Retry', async () => {
  const get = mockApi([entry(1, 'カフェ', 'cafe')], [])
  renderTab()
  await screen.findByRole('button', { name: /カフェ/ })
  get.mockRejectedValueOnce(new Error('down'))
  await userEvent.click(screen.getByText('reload'))
  expect(await screen.findByText('Could not load the glossary.')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /カフェ/ })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
  await act(async () => {})
  expect(screen.queryByText('Could not load the glossary.')).not.toBeInTheDocument()
  expect(within(screen.getByRole('region', { name: 'Glossary terms' })).getByRole('button', { name: /カフェ/ })).toBeInTheDocument()
})

test('the detail back link clears the item', async () => {
  mockApi([entry(1, 'カフェ', 'cafe')], [])
  const router = renderTab('/p/s/reference?item=e1')
  await userEvent.click(await screen.findByRole('button', { name: 'Back to list' }))
  expect(router.state.location.search).toBe('')
})

test('a live entry opens its detail card with the pair and facts', async () => {
  mockApi([entry(1, 'カフェ', 'cafe')], [])
  renderTab('/p/s/reference?item=e1')
  const card = await screen.findByRole('region', { name: 'Glossary detail' })
  expect(within(card).getByText('Category')).toBeInTheDocument()
  expect(within(card).getByText('cafe')).toBeInTheDocument()
})

test('a stale ?item= falls back to the first waiting row without touching the URL', async () => {
  mockApi([entry(1, 'カフェ', 'cafe')], [proposal(5, '常連さん', 'regular')])
  const router = renderTab('/p/s/reference?item=e99')
  expect(await screen.findByRole('button', { name: /常連さん/ })).toHaveAttribute('aria-current', 'true')
  expect(router.state.location.search).toBe('?item=e99')
})

test('a stale ?item= with nothing waiting falls back to the first live entry', async () => {
  mockApi([entry(1, 'カフェ', 'cafe')], [])
  renderTab('/p/s/reference?item=p99')
  expect(await screen.findByRole('button', { name: /カフェ/ })).toHaveAttribute('aria-current', 'true')
  const card = screen.getByRole('region', { name: 'Glossary detail' })
  expect(within(card).getByText('Category')).toBeInTheDocument()
})

test('one entry with a new form and a flag: each row opens the entry with its own box focused', async () => {
  const live = { ...entry(7, '常連さん', 'regular'), kind: 'flexible' as const }
  mockApi([live], [], [pendingForm(92, 'patron')], [flag(5, 'guest')])
  window.HTMLElement.prototype.scrollIntoView = vi.fn()
  const router = renderTab('/p/s/reference?item=f92')
  const card = await screen.findByRole('region', { name: 'Glossary detail' })
  expect(within(card).getByText('Flagged by the judge').closest('div')).not.toHaveClass('ref-arrived')
  expect(within(card).getAllByRole('listitem').at(-1)).toHaveClass('ref-arrived')
  router.navigate('/p/s/reference?item=x5')
  await vi.waitFor(() => expect(within(screen.getByRole('region', { name: 'Glossary detail' })).getByText('Flagged by the judge').closest('div')).toHaveClass('ref-arrived'))
})

test('Keep saves the typed when-note trimmed, re-reads and tells the page', async () => {
  const live = entry(7, '常連さん', 'regular')
  const get = mockApi([live], [], [pendingForm(92, 'patron')])
  const keep = vi.spyOn(api, 'keepGlossaryForm').mockResolvedValue(listed(92, 'patron'))
  const onChanged = vi.fn()
  const router = createMemoryRouter(
    [{ path: '/p/:slug/reference', element: <GlossaryTab slug="s" reloadKey={0} onChanged={onChanged} onDirtyChange={() => {}} /> }],
    { initialEntries: ['/p/s/reference?item=f92'] },
  )
  render(<RouterProvider router={router} />)
  await userEvent.type(await screen.findByLabelText('When should this form be used?'), '  When Ria teases her ')
  const reads = get.mock.calls.length
  await userEvent.click(screen.getByRole('button', { name: 'Keep' }))
  expect(keep).toHaveBeenCalledWith('s', 92, { when_note: 'When Ria teases her' })
  await vi.waitFor(() => expect(get.mock.calls.length).toBe(reads + 1))
  expect(onChanged).toHaveBeenCalled()
})

test('a 404 on a write re-reads and shows no message; another error shows its detail', async () => {
  const get = mockApi([entry(7, '常連さん', 'regular')], [], [], [flag(5, 'guest')])
  const remove = vi.spyOn(api, 'removeGlossaryForm').mockRejectedValueOnce(new api.ApiError(404, { detail: 'Not found' }))
  renderTab('/p/s/reference?item=x5')
  await userEvent.click(await screen.findByRole('button', { name: 'Dismiss' }))
  await vi.waitFor(() => expect(get).toHaveBeenCalledTimes(2))
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  remove.mockRejectedValueOnce(new api.ApiError(409, { detail: 'The entry was changed.' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Dismiss' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('The entry was changed.')
})

test('rolling back an accepted entry selects the proposal it returns', async () => {
  const accepted = {
    ...proposal(3, 'カフェ', 'cafe'), status: 'accepted' as const,
    payload: { ...proposal(3, 'カフェ', 'cafe').payload, live: { state: 'same' as const, entry: { id: 1 } } },
  } as unknown as GlossaryProposal
  mockApi([entry(1, 'カフェ', 'cafe')], [accepted])
  vi.spyOn(api, 'rollbackProposal').mockResolvedValue({ ...accepted, status: 'pending' })
  const router = renderTab('/p/s/reference?item=e1')
  await userEvent.click(await screen.findByRole('button', { name: 'Roll back' }))
  await vi.waitFor(() => expect(router.state.location.search).toBe('?item=p3'))
})

function renderEditable(initial: string, dirty = vi.fn()) {
  const router = createMemoryRouter(
    [{ path: '/p/:slug/reference', element: <GlossaryTab slug="s" reloadKey={0} onChanged={() => {}} onDirtyChange={dirty} /> }],
    { initialEntries: [initial] },
  )
  render(<RouterProvider router={router} />)
  return router
}

test('Edit opens the form; Save entry updates the entry and returns to the read view', async () => {
  mockApi([entry(1, 'カフェ', 'cafe')], [])
  const update = vi.spyOn(api, 'updateGlossaryEntry').mockResolvedValue(entry(1, 'カフェ', 'coffee shop'))
  const dirty = vi.fn()
  renderEditable('/p/s/reference?item=e1', dirty)
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  const field = screen.getByLabelText('English')
  await userEvent.clear(field)
  await userEvent.type(field, 'coffee shop')
  expect(dirty).toHaveBeenLastCalledWith(true)
  await userEvent.click(screen.getByRole('button', { name: 'Save entry' }))
  expect(update).toHaveBeenCalledWith('s', 1, expect.objectContaining({ target_term: 'coffee shop' }))
  expect(await screen.findByRole('button', { name: 'Edit' })).toBeInTheDocument()
  expect(screen.queryByLabelText('English')).not.toBeInTheDocument()
  expect(dirty).toHaveBeenLastCalledWith(false)
})

test('a failed save keeps the form open with the error', async () => {
  mockApi([entry(1, 'カフェ', 'cafe')], [])
  vi.spyOn(api, 'updateGlossaryEntry').mockRejectedValue(new api.ApiError(422, { detail: 'English is required.' }))
  renderEditable('/p/s/reference?item=e1')
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  await userEvent.type(screen.getByLabelText('English'), 'x')
  await userEvent.click(screen.getByRole('button', { name: 'Save entry' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('English is required.')
  expect(screen.getByLabelText('English')).toHaveValue('cafex')
})

test('Add term saves a new entry and opens it; the guard is told before the URL changes', async () => {
  mockApi([entry(1, 'カフェ', 'cafe')], [])
  const created = entry(9, '新語', 'new term')
  vi.spyOn(api, 'createGlossaryEntry').mockResolvedValue(created)
  const calls: string[] = []
  const router = renderEditable('/p/s/reference?item=e1', (d) => calls.push(`dirty:${d}`))
  router.subscribe((s) => calls.push(`url:${s.location.search}`))
  await userEvent.click(await screen.findByRole('button', { name: 'Add term' }))
  await userEvent.type(screen.getByLabelText('Japanese'), '新語')
  await userEvent.type(screen.getByLabelText('English'), 'new term')
  await userEvent.click(screen.getByRole('button', { name: 'Save entry' }))
  await vi.waitFor(() => expect(router.state.location.search).toBe('?item=e9'))
  expect(api.createGlossaryEntry).toHaveBeenCalledWith('s', expect.objectContaining({ source_term: '新語', target_term: 'new term' }))
  const urlAt = calls.indexOf('url:?item=e9')
  const lastTrue = calls.lastIndexOf('dirty:true', urlAt)
  expect(calls.indexOf('dirty:false', lastTrue)).toBeLessThan(urlAt)
})

test('a poll while editing keeps the typed text and still reports dirty', async () => {
  mockApi([entry(1, 'カフェ', 'cafe')], [])
  const dirty = vi.fn()
  render(
    <RouterProvider
      router={createMemoryRouter([{ path: '/p/:slug/reference', element: <ReloadHarness dirty={dirty} /> }], { initialEntries: ['/p/s/reference?item=e1'] })}
    />,
  )
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  await userEvent.type(screen.getByLabelText('English'), 'XYZ')
  await userEvent.click(screen.getByText('reload'))
  await act(async () => {})
  expect(screen.getByLabelText('English')).toHaveValue('cafeXYZ')
  expect(dirty).toHaveBeenLastCalledWith(true)
})

function ReloadHarness({ dirty }: { dirty: (d: boolean) => void }) {
  const [key, setKey] = useState(0)
  return (
    <>
      <button onClick={() => setKey((k) => k + 1)}>reload</button>
      <GlossaryTab slug="s" reloadKey={key} onChanged={() => {}} onDirtyChange={dirty} />
    </>
  )
}

test('when the entry being edited is gone, the form closes with an alert', async () => {
  const get = mockApi([entry(1, 'カフェ', 'cafe'), entry(2, '叔母さん', 'aunt')], [])
  render(
    <RouterProvider
      router={createMemoryRouter([{ path: '/p/:slug/reference', element: <ReloadHarness dirty={() => {}} /> }], { initialEntries: ['/p/s/reference?item=e1'] })}
    />,
  )
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  get.mockResolvedValue([entry(2, '叔母さん', 'aunt')])
  await userEvent.click(screen.getByText('reload'))
  expect(await screen.findByRole('alert')).toHaveTextContent('This entry was deleted.')
  expect(screen.queryByLabelText('English')).not.toBeInTheDocument()
})

test('Delete removes the entry and clears the selection', async () => {
  mockApi([entry(1, 'カフェ', 'cafe')], [])
  const del = vi.spyOn(api, 'deleteGlossaryEntry').mockResolvedValue(undefined)
  const router = renderEditable('/p/s/reference?item=e1')
  await userEvent.click(await screen.findByRole('button', { name: 'Delete' }))
  expect(del).toHaveBeenCalledWith('s', 1)
  await vi.waitFor(() => expect(router.state.location.search).toBe(''))
})

test('Add term is disabled while an edit is open, and the typed draft stays', async () => {
  mockApi([entry(1, 'カフェ', 'cafe')], [])
  renderEditable('/p/s/reference?item=e1')
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  await userEvent.type(screen.getByLabelText('English'), 'XYZ')
  const add = screen.getByRole('button', { name: 'Add term' })
  expect(add).toBeDisabled()
  await userEvent.click(add)
  expect(screen.getByLabelText('English')).toHaveValue('cafeXYZ')
})
