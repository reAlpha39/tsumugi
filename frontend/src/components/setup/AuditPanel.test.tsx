import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '../../services/api'
import { ApiError } from '../../services/api'
import { auditProposal } from '../../test/factories'
import type { AuditJob, AuditOut, AuditProposal } from '../../types'
import { AuditPanel } from './AuditPanel'

const job = (overrides: Partial<AuditJob> = {}): AuditJob => ({
  id: 7, status: 'done', chunks_done: 3, chunks_total: 3,
  started_at: '2026-11-14T01:00:00', finished_at: '2026-11-14T01:05:00',
  summary: {}, errors: 0, error: null, ...overrides,
})
const out = (items: AuditProposal[], j: AuditJob | null = null): AuditOut => ({
  job: j,
  counts: {
    waiting: items.filter((i) => i.status === 'pending' || i.status === 'flagged').length,
    accepted: items.filter((i) => i.status === 'accepted').length,
    declined: items.filter((i) => i.status === 'declined').length,
    rejected: items.filter((i) => i.status === 'rejected').length,
  },
  items,
})
const withStatus = (id: number, status: AuditProposal['status']) => auditProposal(id, { status })

function mount(props: Partial<Parameters<typeof AuditPanel>[0]> = {}) {
  const onWaitingCount = vi.fn()
  const onJobChange = vi.fn()
  const view = render(
    <MemoryRouter><AuditPanel slug="dc5" refreshKey={0} onWaitingCount={onWaitingCount} onJobChange={onJobChange} {...props} /></MemoryRouter>,
  )
  return { onWaitingCount, onJobChange, ...view }
}

describe('AuditPanel', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  it('lists only waiting proposals open and the rest collapsed', async () => {
    vi.spyOn(api, 'getAudit').mockResolvedValue(out([
      withStatus(1, 'pending'), withStatus(2, 'flagged'), withStatus(3, 'accepted'), withStatus(4, 'declined'), withStatus(5, 'rejected'),
    ]))
    mount()
    expect(await screen.findByRole('article', { name: /羽休山1 audit proposal/ })).toBeVisible()
    expect(screen.getByRole('article', { name: /羽休山2 audit proposal/ })).toBeVisible()
    for (const label of ['Accepted (1)', 'Declined (1)', 'Rejected (1)']) {
      const summary = screen.getByText(label)
      expect(summary.tagName).toBe('SUMMARY')
      expect(summary.closest('details')).not.toHaveAttribute('open')
    }
    expect(screen.getByText('Accepted (1)').closest('details')).toContainElement(screen.getByRole('article', { name: /羽休山3 audit proposal/, hidden: true }))
  })

  it('omits collapsed sections that are empty', async () => {
    vi.spyOn(api, 'getAudit').mockResolvedValue(out([withStatus(1, 'pending')]))
    mount()
    await screen.findByRole('article', { name: /羽休山1/ })
    expect(screen.queryByText(/^Accepted \(/)).toBeNull()
    expect(screen.queryByText(/^Declined \(/)).toBeNull()
    expect(screen.queryByText(/^Rejected \(/)).toBeNull()
  })

  it('reports the waiting count and the job', async () => {
    const j = job()
    vi.spyOn(api, 'getAudit').mockResolvedValue(out([withStatus(1, 'pending'), withStatus(2, 'flagged'), withStatus(3, 'accepted')], j))
    const { onWaitingCount, onJobChange } = mount()
    await screen.findByRole('article', { name: /羽休山1/ })
    expect(onWaitingCount).toHaveBeenLastCalledWith(2)
    expect(onJobChange).toHaveBeenLastCalledWith(j)
  })

  it('shows the empty states', async () => {
    const spy = vi.spyOn(api, 'getAudit').mockResolvedValue(out([]))
    const first = mount()
    expect(screen.getByText('Loading the term audit…')).toBeInTheDocument()
    expect(await screen.findByText(/No audit yet\. Audit terms reads the translated lines and proposes glossary entries for names rendered more than one way\./)).toBeInTheDocument()
    first.unmount()

    spy.mockResolvedValue(out([withStatus(3, 'accepted')], job()))
    mount()
    expect(await screen.findByText('Nothing waits for you.')).toBeInTheDocument()
  })

  it('shows the last run summary line', async () => {
    const summary = { audit: { checked: 40, accepted: 12, judged: 3, declined: 20, waiting: 5, sent_back: 18 }, judge: { asked: 4, accepted: 3, flagged: 1 } }
    vi.spyOn(api, 'getAudit').mockResolvedValue(out([withStatus(1, 'pending')], job({ summary })))
    mount()
    expect(await screen.findByText(/Last audit .*: 40 terms checked, 12 accepted automatically, 3 settled by the Judge, 20 declined, 5 left for you, 18 lines sent back/)).toBeInTheDocument()
    expect(screen.getByText(/^Judge: 4 asked/)).toBeInTheDocument()
  })

  it('shows why a stopped audit stopped', async () => {
    vi.spyOn(api, 'getAudit').mockResolvedValue(out([], job({ status: 'failed', error: 'runner timed out' })))
    mount()
    expect(await screen.findByText('The last audit stopped: runner timed out')).toBeInTheDocument()
  })

  it('shows batch progress with Stop while the job runs', async () => {
    vi.spyOn(api, 'getAudit').mockResolvedValue(out([], job({ status: 'running', chunks_done: 2, chunks_total: 5, finished_at: null })))
    mount()
    expect(await screen.findByText('Batch 2 of 5')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Stop' })).toBeInTheDocument()
  })

  it('shows a spinner and a progress bar while the job runs', async () => {
    vi.spyOn(api, 'getAudit').mockResolvedValue(out([], job({ status: 'running', chunks_done: 2, chunks_total: 5, finished_at: null })))
    mount()
    expect(await screen.findByText('Auditing terms')).toBeInTheDocument()
    expect(screen.getByTestId('audit-spinner')).toBeInTheDocument()
    const bar = screen.getByRole('progressbar', { name: 'Audit progress' })
    expect(bar).toHaveAttribute('aria-valuenow', '2')
    expect(bar).toHaveAttribute('aria-valuemax', '5')
  })

  it('shows the spinner but no bar before the batches are known', async () => {
    vi.spyOn(api, 'getAudit').mockResolvedValue(out([], job({ status: 'queued', chunks_done: 0, chunks_total: 0, finished_at: null })))
    mount()
    expect(await screen.findByText('Auditing terms')).toBeInTheDocument()
    expect(screen.getByTestId('audit-spinner')).toBeInTheDocument()
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument()
  })

  it('shows no spinner once the job ends', async () => {
    vi.spyOn(api, 'getAudit').mockResolvedValue(out([], job({ status: 'done' })))
    mount()
    await screen.findByText('Nothing waits for you.')
    expect(screen.queryByTestId('audit-spinner')).not.toBeInTheDocument()
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument()
  })

  it('says Starting at 0 of 0', async () => {
    vi.spyOn(api, 'getAudit').mockResolvedValue(out([], job({ status: 'queued', chunks_done: 0, chunks_total: 0, finished_at: null })))
    mount()
    expect(await screen.findByText('Starting')).toBeInTheDocument()
  })

  it('polls while the job runs and stops when it ends', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const spy = vi.spyOn(api, 'getAudit')
      .mockResolvedValueOnce(out([], job({ status: 'running', finished_at: null })))
      .mockResolvedValue(out([], job({ status: 'done' })))
    mount()
    await screen.findByText(/Batch 3 of 3/)
    expect(spy).toHaveBeenCalledTimes(1)
    await act(async () => { await vi.advanceTimersByTimeAsync(2000) })
    expect(spy).toHaveBeenCalledTimes(2)
    await act(async () => { await vi.advanceTimersByTimeAsync(6000) })
    expect(spy).toHaveBeenCalledTimes(2)
  })

  it('Stop stops the audit job', async () => {
    vi.spyOn(api, 'getAudit').mockResolvedValue(out([], job({ id: 9, status: 'running', finished_at: null })))
    const stop = vi.spyOn(api, 'stopJob').mockResolvedValue({} as never)
    mount()
    await userEvent.click(await screen.findByRole('button', { name: 'Stop' }))
    expect(stop).toHaveBeenCalledWith('dc5', 9)
  })

  it('an action reloads the list', async () => {
    const spy = vi.spyOn(api, 'getAudit').mockResolvedValue(out([withStatus(1, 'pending')]))
    const accept = vi.spyOn(api, 'acceptProposal').mockResolvedValue({} as never)
    mount()
    await userEvent.click(await screen.findByRole('button', { name: 'Use Haneyasumi' }))
    expect(accept).toHaveBeenCalledWith('dc5', 1, { english: 'Haneyasumi', kind: 'fixed' })
    await waitFor(() => expect(spy).toHaveBeenCalledTimes(2))
  })

  it('a 409 reloads and shows why', async () => {
    const spy = vi.spyOn(api, 'getAudit').mockResolvedValue(out([withStatus(1, 'pending')]))
    vi.spyOn(api, 'rejectProposal').mockRejectedValue(new ApiError(409, { detail: 'proposal is already accepted' }))
    mount()
    await userEvent.click(await screen.findByRole('button', { name: 'Not a term' }))
    expect(await screen.findByText('proposal is already accepted')).toBeInTheDocument()
    expect(spy).toHaveBeenCalledTimes(2)
  })

  it('a 404 reloads and shows nothing more', async () => {
    const spy = vi.spyOn(api, 'getAudit').mockResolvedValue(out([withStatus(1, 'pending')]))
    vi.spyOn(api, 'rejectProposal').mockRejectedValue(new ApiError(404, { detail: 'not found' }))
    mount()
    await userEvent.click(await screen.findByRole('button', { name: 'Not a term' }))
    await waitFor(() => expect(spy).toHaveBeenCalledTimes(2))
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('a 422 shows the server reason', async () => {
    vi.spyOn(api, 'getAudit').mockResolvedValue(out([withStatus(1, 'pending')]))
    vi.spyOn(api, 'acceptProposal').mockRejectedValue(new ApiError(422, { detail: 'at most 4 forms' }))
    mount()
    await userEvent.click(await screen.findByRole('button', { name: 'Use Haneyasumi' }))
    expect(await screen.findByText('at most 4 forms')).toBeInTheDocument()
  })

  it('shows a fallback for any other failure', async () => {
    vi.spyOn(api, 'getAudit').mockResolvedValue(out([withStatus(1, 'pending')]))
    vi.spyOn(api, 'rejectProposal').mockRejectedValue(new Error('network'))
    mount()
    await userEvent.click(await screen.findByRole('button', { name: 'Not a term' }))
    expect(await screen.findByText('Could not reject proposal.')).toBeInTheDocument()
  })

  it('Restore and Roll back call their routes', async () => {
    vi.spyOn(api, 'getAudit').mockResolvedValue(out([withStatus(2, 'rejected'), withStatus(3, 'accepted')]))
    const restore = vi.spyOn(api, 'restoreProposal').mockResolvedValue({} as never)
    const rollback = vi.spyOn(api, 'rollbackProposal').mockResolvedValue({} as never)
    mount()
    await userEvent.click(await screen.findByText('Rejected (1)'))
    await userEvent.click(screen.getByRole('button', { name: 'Restore' }))
    expect(restore).toHaveBeenCalledWith('dc5', 2)
    await userEvent.click(screen.getByText('Accepted (1)'))
    await userEvent.click(screen.getByRole('button', { name: 'Roll back' }))
    expect(rollback).toHaveBeenCalledWith('dc5', 3)
  })

  it('reloads when refreshKey changes', async () => {
    const spy = vi.spyOn(api, 'getAudit').mockResolvedValue(out([]))
    const { rerender } = mount()
    await screen.findByText(/No audit yet/)
    rerender(<MemoryRouter><AuditPanel slug="dc5" refreshKey={1} /></MemoryRouter>)
    await waitFor(() => expect(spy).toHaveBeenCalledTimes(2))
  })

  it('shows a load failure with Retry', async () => {
    const spy = vi.spyOn(api, 'getAudit').mockRejectedValueOnce(new Error('down')).mockResolvedValue(out([withStatus(1, 'pending')]))
    mount()
    expect(await screen.findByText('Could not load the term audit.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByRole('article', { name: /羽休山1/ })).toBeInTheDocument()
    expect(spy).toHaveBeenCalledTimes(2)
  })
})
