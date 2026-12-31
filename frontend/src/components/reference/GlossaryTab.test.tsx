import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import type { AuditOut, EntryFlag, GlossaryOut, GlossaryProposal, LinesPage, PendingForm, ProposalsOut } from '../../types'
import { audited, flag, listed, pendingForm } from './entryFixtures'
import { GlossaryTab } from './GlossaryTab'
import { deferred } from '../../test/deferred'
import { loaded } from '../../test/loaded'
import { findToast, mountToaster } from '../../test/toast'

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
  expect(router.state.location.search).toBe('?tab=glossary')
})

test('a live entry opens its detail card with the pair and facts', async () => {
  mockApi([entry(1, 'カフェ', 'cafe')], [])
  renderTab('/p/s/reference?item=e1')
  await loaded()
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
  const scroll = vi.fn()
  window.HTMLElement.prototype.scrollIntoView = scroll
  const router = renderTab('/p/s/reference?item=f92')
  await loaded()
  const card = await screen.findByRole('region', { name: 'Glossary detail' })
  await vi.waitFor(() => expect(scroll.mock.contexts).toContain(within(card).getAllByRole('listitem').at(-1)))
  expect(scroll.mock.contexts).not.toContain(within(card).getByText('Flagged by the judge').closest('div'))
  router.navigate('/p/s/reference?item=x5')
  await vi.waitFor(() => expect(scroll.mock.contexts).toContain(within(screen.getByRole('region', { name: 'Glossary detail' })).getByText('Flagged by the judge').closest('div')))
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
  expect(await findToast()).toHaveTextContent('The entry was changed.')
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
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=glossary&item=p3'))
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
  expect(await findToast()).toHaveTextContent('English is required.')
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
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=glossary&item=e9'))
  expect(api.createGlossaryEntry).toHaveBeenCalledWith('s', expect.objectContaining({ source_term: '新語', target_term: 'new term' }))
  const urlAt = calls.indexOf('url:?tab=glossary&item=e9')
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
  await userEvent.click(screen.getByRole('button', { name: 'Confirm delete' }))
  expect(del).toHaveBeenCalledWith('s', 1)
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=glossary'))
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

// Settle: accept, reject, restore.
const acceptedOf = (p: GlossaryProposal, entryId: number): GlossaryProposal =>
  ({ ...p, status: 'accepted', payload: { ...p.payload, live: { state: 'same', entry: { id: entryId } } } }) as unknown as GlossaryProposal
const reducedMotion = (matches: boolean) =>
  vi.stubGlobal('matchMedia', (query: string) => ({ matches, media: query, addEventListener: () => {}, removeEventListener: () => {} }))

test('accepting moves the row out of Waiting and selects the new entry with the arrive mark', async () => {
  reducedMotion(true)
  const p = proposal(301, '主人', 'master')
  const get = mockApi([], [p])
  const accept = vi.spyOn(api, 'acceptProposal').mockResolvedValue(acceptedOf(p, 12))
  const router = renderTab('/p/s/reference?item=p301')
  await screen.findByRole('button', { name: 'Edit, then accept' })
  get.mockResolvedValue([entry(12, '主人', 'master')])
  vi.mocked(api.getProposals).mockResolvedValue(proposalsOut([acceptedOf(p, 12)]))
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=glossary&item=e12'))
  expect(accept).toHaveBeenCalledWith('s', 301, undefined)
  await vi.waitFor(() => expect(screen.getByRole('button', { name: /主人/ })).toHaveClass('ref-arrived'))
  expect(screen.queryByText(/Waiting for you/)).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: /主人/ })).toHaveAttribute('aria-current', 'true')
  vi.unstubAllGlobals()
})

test('the leaving row stays collapsed until the re-read lands, then goes', async () => {
  reducedMotion(false)
  const p = proposal(301, '主人', 'master')
  const get = mockApi([], [p])
  let resolve!: (v: GlossaryProposal) => void
  vi.spyOn(api, 'acceptProposal').mockReturnValue(new Promise((r) => (resolve = r)) as Promise<never>)
  renderTab('/p/s/reference?item=p301')
  await userEvent.click(await screen.findByRole('button', { name: 'Accept' }))
  expect(screen.getByRole('button', { name: /主人/ })).toHaveClass('ref-leaving')
  get.mockResolvedValue([entry(12, '主人', 'master')])
  vi.mocked(api.getProposals).mockResolvedValue(proposalsOut([acceptedOf(p, 12)]))
  await act(async () => resolve(acceptedOf(p, 12)))
  await vi.waitFor(() => expect(screen.queryByText(/Waiting for you/)).not.toBeInTheDocument())
  expect(document.querySelector('.ref-leaving')).toBeNull()
  vi.unstubAllGlobals()
})

test('Edit, then accept sends the edited fields; the guard is told before the URL changes', async () => {
  reducedMotion(true)
  const p = proposal(301, '主人', 'master')
  const get = mockApi([], [p])
  const accept = vi.spyOn(api, 'acceptProposal').mockResolvedValue(acceptedOf(p, 12))
  const calls: string[] = []
  const router = renderEditable('/p/s/reference?item=p301', (d) => calls.push(`dirty:${d}`))
  router.subscribe((s) => calls.push(`url:${s.location.search}`))
  await userEvent.click(await screen.findByRole('button', { name: 'Edit, then accept' }))
  const english = screen.getByLabelText('English')
  await userEvent.clear(english)
  await userEvent.type(english, 'the master')
  get.mockResolvedValue([entry(12, '主人', 'the master')])
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=glossary&item=e12'))
  expect(accept).toHaveBeenCalledWith('s', 301, expect.objectContaining({ english: 'the master' }))
  const urlAt = calls.indexOf('url:?tab=glossary&item=e12')
  const lastTrue = calls.lastIndexOf('dirty:true', urlAt)
  expect(lastTrue).toBeGreaterThan(-1)
  expect(calls.indexOf('dirty:false', lastTrue)).toBeLessThan(urlAt)
  vi.unstubAllGlobals()
})

test('an accept with no live entry in the reply selects the next waiting row', async () => {
  reducedMotion(true)
  const p = proposal(301, '主人', 'master')
  mockApi([], [p, proposal(302, '常連', 'regular')])
  vi.spyOn(api, 'acceptProposal').mockResolvedValue({ ...p, status: 'accepted' })
  const router = renderTab('/p/s/reference?item=p301')
  await userEvent.click(await screen.findByRole('button', { name: 'Accept' }))
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=glossary&item=p302'))
  vi.unstubAllGlobals()
})

test('rejecting selects the next waiting row, else the first live row', async () => {
  reducedMotion(true)
  const a = proposal(301, '主人', 'master')
  mockApi([entry(1, 'カフェ', 'cafe')], [a])
  const reject = vi.spyOn(api, 'rejectProposal').mockResolvedValue({ ...a, status: 'rejected' })
  const router = renderTab('/p/s/reference?item=p301')
  await userEvent.click(await screen.findByRole('button', { name: 'Reject' }))
  expect(reject).toHaveBeenCalledWith('s', 301)
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=glossary&item=e1'))
  vi.unstubAllGlobals()
})

test('restoring a rejected proposal selects it', async () => {
  const r = { ...proposal(301, '主人', 'master'), status: 'rejected' as const }
  mockApi([], [r])
  const restore = vi.spyOn(api, 'restoreProposal').mockResolvedValue({ ...r, status: 'pending' })
  const router = renderTab('/p/s/reference?item=p301&filter=rejected')
  await userEvent.click(await screen.findByRole('button', { name: 'Restore' }))
  expect(restore).toHaveBeenCalledWith('s', 301)
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=glossary&filter=rejected&item=p301'))
})

test('an accept answered 409 re-reads and shows the detail even when the row is gone; a 404 re-reads silently', async () => {
  reducedMotion(true)
  const p = proposal(301, '主人', 'master')
  mockApi([entry(1, 'カフェ', 'cafe')], [p])
  const accept = vi.spyOn(api, 'acceptProposal').mockRejectedValueOnce(new api.ApiError(404, { detail: 'Not found' }))
  renderTab('/p/s/reference?item=p301')
  const first = vi.mocked(api.getProposals)
  await userEvent.click(await screen.findByRole('button', { name: 'Accept' }))
  await vi.waitFor(() => expect(first).toHaveBeenCalledTimes(2))
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: /主人/ })).not.toHaveClass('ref-leaving')

  accept.mockRejectedValueOnce(new api.ApiError(409, { detail: 'Already decided.' }))
  first.mockResolvedValue(proposalsOut([]))
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  expect(await findToast()).toHaveTextContent('Already decided.')
  await vi.waitFor(() => expect(screen.queryByRole('button', { name: /主人/ })).not.toBeInTheDocument())
  expect(screen.getByRole('alert')).toHaveTextContent('Already decided.')
  vi.unstubAllGlobals()
})

test('a write error toast stays when another row is opened', async () => {
  reducedMotion(true)
  mockApi([entry(1, 'カフェ', 'cafe')], [proposal(301, '主人', 'master')])
  vi.spyOn(api, 'rejectProposal').mockRejectedValue(new api.ApiError(409, { detail: 'Already decided.' }))
  renderTab('/p/s/reference?item=p301')
  await userEvent.click(await screen.findByRole('button', { name: 'Reject' }))
  expect(await findToast()).toHaveTextContent('Already decided.')
  await userEvent.click(screen.getByRole('button', { name: /カフェ/ }))
  expect(screen.getByText('Already decided.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: /主人/ }))
  expect(screen.getByText('Already decided.')).toBeInTheDocument()
  vi.unstubAllGlobals()
})

// Item 1: after a write the detail stays on the item acted on until the re-read lands.
test('Keep on a pending form opened as ?item=f<id> lands on its entry, not the first waiting row', async () => {
  const live = { ...entry(7, '常連さん', 'regular'), kind: 'flexible' as const }
  mockApi([live], [proposal(5, '先輩', 'senior')], [pendingForm(92, 'patron')])
  vi.spyOn(api, 'keepGlossaryForm').mockResolvedValue(listed(92, 'patron'))
  const router = renderTab('/p/s/reference?item=f92')
  await userEvent.type(await screen.findByLabelText('When should this form be used?'), 'When Ria teases her')
  const keep = screen.getByRole('button', { name: 'Keep' })
  vi.mocked(api.getPendingForms).mockResolvedValue([])
  await userEvent.click(keep)
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=glossary&item=e7'))
  await loaded()
  const card = await screen.findByRole('region', { name: 'Glossary detail' })
  await vi.waitFor(() => expect(within(card).getByText('Category')).toBeInTheDocument())
  expect(within(card).queryByText('senior')).not.toBeInTheDocument()
  expect(router.state.location.search).toBe('?tab=glossary&item=e7')
})

test('Dismiss on a flag opened as ?item=x<id> lands on its entry', async () => {
  mockApi([entry(7, '常連さん', 'regular')], [proposal(5, '先輩', 'senior')], [], [flag(5, 'guest')])
  vi.spyOn(api, 'removeGlossaryForm').mockResolvedValue(undefined)
  const router = renderTab('/p/s/reference?item=x5')
  const dismiss = await screen.findByRole('button', { name: 'Dismiss' })
  vi.mocked(api.getEntryFlags).mockResolvedValue([])
  await userEvent.click(dismiss)
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=glossary&item=e7'))
  const card = screen.getByRole('region', { name: 'Glossary detail' })
  await vi.waitFor(() => expect(within(card).getByText('Category')).toBeInTheDocument())
  expect(within(card).queryByText('senior')).not.toBeInTheDocument()
})

test('while the re-read after an Accept is pending the detail keeps the accepted proposal with no live buttons', async () => {
  reducedMotion(true)
  const p = proposal(301, '主人', 'master')
  const other = proposal(302, '常連', 'regular')
  const get = mockApi([], [p, other])
  vi.spyOn(api, 'acceptProposal').mockResolvedValue(acceptedOf(p, 12))
  const router = renderTab('/p/s/reference?item=p301')
  await screen.findByRole('button', { name: 'Edit, then accept' })
  let release!: (v: GlossaryOut[]) => void
  get.mockReturnValue(new Promise<GlossaryOut[]>((r) => (release = r)))
  vi.mocked(api.getProposals).mockResolvedValue(proposalsOut([acceptedOf(p, 12), other]))
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=glossary&item=e12'))
  const card = screen.getByRole('region', { name: 'Glossary detail' })
  for (const name of ['Accept', 'Reject', 'Edit, then accept']) {
    const button = within(card).queryByRole('button', { name })
    if (button) expect(button).toBeDisabled()
  }
  expect(within(card).queryByText('常連')).not.toBeInTheDocument()
  expect(within(card).queryByText('regular')).not.toBeInTheDocument()
  await act(async () => release([entry(12, '主人', 'master')]))
  await vi.waitFor(() => expect(within(screen.getByRole('region', { name: 'Glossary detail' })).getByText('Category')).toBeInTheDocument())
  vi.unstubAllGlobals()
})

// Item 2: a slow reply is not thrown away by the next reload tick.
function deferredGlossary() {
  const get = vi.spyOn(api, 'getGlossary')
  const pending: ((v: GlossaryOut[]) => void)[] = []
  get.mockImplementation(() => new Promise<GlossaryOut[]>((r) => pending.push(r)))
  vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([]))
  vi.spyOn(api, 'getPendingForms').mockResolvedValue([])
  vi.spyOn(api, 'getEntryFlags').mockResolvedValue([])
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 0, items: [] } as unknown as LinesPage)
  vi.spyOn(api, 'getLineDetail').mockRejectedValue(new Error('none'))
  vi.spyOn(api, 'getAudit').mockResolvedValue(auditOut)
  return pending
}

test('a first load slower than two reload ticks still lands', async () => {
  const pending = deferredGlossary()
  renderTab()
  await act(async () => {})
  await userEvent.click(screen.getByText('reload'))
  await userEvent.click(screen.getByText('reload'))
  expect(pending).toHaveLength(3)
  await act(async () => pending[0]([entry(1, 'カフェ', 'cafe')]))
  expect(await screen.findByRole('button', { name: /カフェ/ })).toBeInTheDocument()
})

test('an older reply arriving after a newer one does not overwrite it', async () => {
  const pending = deferredGlossary()
  renderTab()
  await act(async () => {})
  await userEvent.click(screen.getByText('reload'))
  await act(async () => pending[1]([entry(1, 'カフェ', 'cafe'), entry(2, '叔母さん', 'aunt')]))
  expect(await screen.findByRole('button', { name: /叔母さん/ })).toBeInTheDocument()
  await act(async () => pending[0]([entry(1, 'カフェ', 'cafe')]))
  expect(screen.getByRole('button', { name: /叔母さん/ })).toBeInTheDocument()
})

test('a poll load in flight when Accept succeeds does not end the re-read window or the leave motion', async () => {
  reducedMotion(false)
  const p = proposal(301, '主人', 'master')
  const other = proposal(302, '常連', 'regular')
  const get = mockApi([], [p, other])
  vi.spyOn(api, 'acceptProposal').mockResolvedValue(acceptedOf(p, 12))
  const router = renderTab('/p/s/reference?item=p301')
  await screen.findByRole('button', { name: 'Edit, then accept' })
  let releasePoll!: (v: GlossaryOut[]) => void
  let releaseAfter!: (v: GlossaryOut[]) => void
  get.mockReturnValueOnce(new Promise<GlossaryOut[]>((r) => (releasePoll = r)))
  await userEvent.click(screen.getByText('reload')) // the poll, issued before the write
  get.mockReturnValue(new Promise<GlossaryOut[]>((r) => (releaseAfter = r)))
  vi.mocked(api.getProposals).mockResolvedValue(proposalsOut([acceptedOf(p, 12), other]))
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=glossary&item=e12'))
  await vi.waitFor(() => expect(get).toHaveBeenCalledTimes(3))
  await act(async () => releasePoll([])) // pre-write data: the proposal still waits
  const card = screen.getByRole('region', { name: 'Glossary detail' })
  for (const name of ['Accept', 'Reject', 'Edit, then accept']) {
    const button = within(card).queryByRole('button', { name })
    if (button) expect(button).toBeDisabled()
  }
  expect(within(card).queryByText('常連')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: /主人/ })).toHaveClass('ref-leaving')
  await act(async () => releaseAfter([entry(12, '主人', 'master')]))
  await vi.waitFor(() => expect(within(screen.getByRole('region', { name: 'Glossary detail' })).getByText('Category')).toBeInTheDocument())
  vi.unstubAllGlobals()
})

test('a when-note typed on one entry does not come back after moving to another entry and back', async () => {
  const flexible = (id: number, source: string, target: string): GlossaryOut => ({ ...entry(id, source, target), kind: 'flexible' })
  mockApi(
    [flexible(1, 'カフェ', 'cafe'), flexible(2, '叔母さん', 'aunt')], [],
    [pendingForm(11, 'coffee shop', { entry_id: 1, source_term: 'カフェ', main_form: 'cafe' }), pendingForm(12, 'auntie', { entry_id: 2, source_term: '叔母さん', main_form: 'aunt' })],
  )
  const dirty = vi.fn()
  renderEditable('/p/s/reference?item=e1', dirty)
  await userEvent.type(await screen.findByLabelText('When should this form be used?'), 'a cosy one')
  expect(dirty).toHaveBeenLastCalledWith(true)
  await userEvent.click(screen.getAllByRole('button', { name: /叔母さん/ }).at(-1)!) // the live row, after the Waiting one
  expect(await screen.findByText('auntie')).toBeInTheDocument()
  await userEvent.click(screen.getAllByRole('button', { name: /カフェ/ }).at(-1)!)
  expect(await screen.findByLabelText('When should this form be used?')).toHaveValue('')
  expect(dirty).toHaveBeenLastCalledWith(false)
})

test('Delete with a typed when-note leaves nothing reported unsaved', async () => {
  const flexible: GlossaryOut = { ...entry(1, 'カフェ', 'cafe'), kind: 'flexible' }
  mockApi([flexible], [], [pendingForm(11, 'coffee shop', { entry_id: 1, source_term: 'カフェ', main_form: 'cafe' })])
  vi.spyOn(api, 'deleteGlossaryEntry').mockResolvedValue(undefined)
  const calls: string[] = []
  const router = renderEditable('/p/s/reference?item=e1', (d) => calls.push(`dirty:${d}`))
  router.subscribe((s) => calls.push(`url:${s.location.search}`))
  await userEvent.type(await screen.findByLabelText('When should this form be used?'), 'note')
  await userEvent.click(screen.getByRole('button', { name: 'Delete' }))
  await userEvent.click(screen.getByRole('button', { name: 'Confirm delete' }))
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=glossary'))
  const urlAt = calls.indexOf('url:?tab=glossary')
  const lastTrue = calls.lastIndexOf('dirty:true', urlAt)
  expect(calls.indexOf('dirty:false', lastTrue)).toBeGreaterThan(-1)
  expect(calls.indexOf('dirty:false', lastTrue)).toBeLessThan(urlAt)
})

test('the tab reads only the accepted audit proposals, and an entry the audit made shows it in History', async () => {
  mockApi([entry(1, '常連さん', 'regular')], [])
  const made = audited('audit')
  const live = { ...made, payload: { ...made.payload, live: { state: 'same', entry: { id: 1 } } } }
  vi.mocked(api.getAudit).mockResolvedValue({ items: [live] } as unknown as AuditOut)
  renderTab('/p/s/reference?item=e1')
  expect(await screen.findByText(/^Term audit · /)).toBeInTheDocument()
  expect(api.getAudit).toHaveBeenCalledWith('s', 'accepted')
  expect(vi.mocked(api.getAudit).mock.calls.every((call) => call[1] === 'accepted')).toBe(true)
})

test('a reload reads the audit again only when an entry appeared or went away', async () => {
  const getGlossary = mockApi([entry(1, 'カフェ', 'cafe')], [])
  const getAudit = vi.mocked(api.getAudit)
  renderTab()
  await screen.findByRole('button', { name: /カフェ/ })
  expect(getAudit).toHaveBeenCalledTimes(1)
  await userEvent.click(screen.getByRole('button', { name: 'reload' }))
  await vi.waitFor(() => expect(getGlossary).toHaveBeenCalledTimes(2))
  expect(getAudit).toHaveBeenCalledTimes(1) // same entries: the cached audit is used
  getGlossary.mockResolvedValue([entry(1, 'カフェ', 'cafe'), entry(2, '叔母さん', 'aunt')])
  await userEvent.click(screen.getByRole('button', { name: 'reload' }))
  await screen.findByRole('button', { name: /叔母さん/ })
  expect(getAudit).toHaveBeenCalledTimes(2) // a new entry may be the audit's
  getGlossary.mockResolvedValue([entry(2, '叔母さん', 'aunt')])
  await userEvent.click(screen.getByRole('button', { name: 'reload' }))
  await vi.waitFor(() => expect(getAudit).toHaveBeenCalledTimes(3)) // an entry went away
})

test('?item= naming a person row, which lives on Characters, opens the first row instead', async () => {
  const person = { ...entry(2, '由岐子', 'Yukiko'), category: 'person' as const, character_id: null, owner_ids: [], name_kind: null, name_part: null, mismatch: false }
  mockApi([entry(1, 'カフェ', 'cafe'), person], [])
  const router = renderTab('/p/s/reference?item=e2')
  expect(await screen.findByRole('button', { name: /カフェ/ })).toHaveAttribute('aria-current', 'true')
  expect(within(screen.getByRole('region', { name: 'Glossary detail' })).getByText('cafe')).toBeInTheDocument()
  expect(screen.queryByText('Yukiko')).not.toBeInTheDocument()
  expect(router.state.location.search).toBe('?item=e2')
})

beforeEach(mountToaster)

// A write that is still out ends by opening another row, which closes any form: nothing may be typed until then.
test('Add term waits while an Accept is out', async () => {
  const p = proposal(5, '常連さん', 'regular')
  mockApi([entry(1, 'カフェ', 'cafe')], [p])
  const answer = deferred<GlossaryProposal>()
  vi.spyOn(api, 'acceptProposal').mockReturnValue(answer.promise)
  renderTab()
  await userEvent.click(await screen.findByRole('button', { name: 'Accept' }))
  const add = screen.getByRole('button', { name: 'Add term' })
  expect(add).toBeDisabled()
  await act(async () => answer.resolve(acceptedOf(p, 1)))
  await vi.waitFor(() => expect(add).toBeEnabled())
})

test('Edit waits while a flag is being dismissed', async () => {
  mockApi([entry(7, '常連さん', 'regular')], [], [], [flag(5, 'guest')])
  const answer = deferred<void>()
  vi.spyOn(api, 'removeGlossaryForm').mockReturnValue(answer.promise)
  renderTab('/p/s/reference?item=x5')
  await userEvent.click(await screen.findByRole('button', { name: 'Dismiss' }))
  expect(screen.getByRole('button', { name: 'Edit' })).toBeDisabled()
  await act(async () => answer.resolve())
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Edit' })).toBeEnabled())
})

test('the fields wait while the entry is saved, and a refused save gives them back with the text', async () => {
  mockApi([entry(1, 'カフェ', 'cafe')], [])
  const answer = deferred<GlossaryOut>()
  vi.spyOn(api, 'updateGlossaryEntry').mockReturnValue(answer.promise)
  renderTab('/p/s/reference?item=e1')
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  await userEvent.type(screen.getByLabelText('English'), 'XYZ')
  await userEvent.click(screen.getByRole('button', { name: 'Save entry' }))
  expect(screen.getByLabelText('English')).toBeDisabled()
  await act(async () => answer.reject(new api.ApiError(409, { detail: 'No.' })))
  await vi.waitFor(() => expect(screen.getByLabelText('English')).toBeEnabled())
  expect(screen.getByLabelText('English')).toHaveValue('cafeXYZ')
})

// A when-note typed for a new form lives in the open entry: whatever replaces that entry would drop it.
const withNewForms = (...forms: PendingForm[]) =>
  mockApi([{ ...entry(7, '常連さん', 'regular'), kind: 'flexible' }, entry(8, 'カフェ', 'cafe')], [], forms)
const notes = () => screen.getAllByRole('textbox', { name: /When should this form be used/ })

test('Add term and Edit wait while a when-note is typed, and come back when it is cleared', async () => {
  withNewForms(pendingForm(92, 'patron'))
  renderTab('/p/s/reference?item=e7')
  await screen.findByRole('button', { name: 'Edit' })
  await userEvent.type(notes()[0], 'in a shop')
  expect(screen.getByRole('button', { name: 'Add term' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Edit' })).toBeDisabled()
  await userEvent.clear(notes()[0])
  expect(screen.getByRole('button', { name: 'Add term' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Edit' })).toBeEnabled()
})

test('a typed when-note stays while the search leaves its entry out', async () => {
  withNewForms(pendingForm(92, 'patron'))
  renderTab()
  await screen.findByRole('button', { name: 'Edit' })
  await userEvent.type(notes()[0], 'in a shop')
  await userEvent.type(screen.getByRole('searchbox'), 'cafe')
  expect(screen.queryByRole('button', { name: /^常連さん/ })).not.toBeInTheDocument()
  expect(notes()[0]).toHaveValue('in a shop')
})

test('an edited proposal that is accepted gives way to its entry', async () => {
  const p = proposal(5, '先輩', 'senior')
  const get = mockApi([entry(8, 'カフェ', 'cafe')], [p])
  vi.spyOn(api, 'acceptProposal').mockImplementation(async () => {
    get.mockResolvedValue([entry(8, 'カフェ', 'cafe'), entry(12, '先輩', 'seniorX')])
    vi.mocked(api.getProposals).mockResolvedValue(proposalsOut([]))
    return acceptedOf(p, 12)
  })
  renderTab()
  await userEvent.click(await screen.findByRole('button', { name: 'Edit, then accept' }))
  expect(screen.getByRole('button', { name: 'Add term' })).toBeEnabled() // nothing typed yet
  await userEvent.type(screen.getByLabelText('English'), 'X')
  expect(screen.getByRole('button', { name: 'Add term' })).toBeDisabled()
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  expect(await screen.findByRole('button', { name: 'Edit' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Add term' })).toBeEnabled()
})
