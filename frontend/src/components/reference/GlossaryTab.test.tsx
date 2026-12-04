import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import type { AuditOut, GlossaryOut, GlossaryProposal, ProposalsOut } from '../../types'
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

function mockApi(entries: GlossaryOut[], proposals: GlossaryProposal[]) {
  const getGlossary = vi.spyOn(api, 'getGlossary').mockResolvedValue(entries)
  vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut(proposals))
  vi.spyOn(api, 'getPendingForms').mockResolvedValue([])
  vi.spyOn(api, 'getEntryFlags').mockResolvedValue([])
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
