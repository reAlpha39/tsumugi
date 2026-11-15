import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { prepareJob } from '../../test/factories'
import type { PrepareJob } from '../../types'
import { formatStarted } from '../logs/format'
import { SetupHeader } from './SetupHeader'

function renderHeader(job: PrepareJob | null) {
  return render(
    <SetupHeader
      job={job}
      pendingCount={5}
      acceptAllCount={5}
      hasProposals={true}
      busy={false}
      onRun={vi.fn()}
      onRunDeclined={vi.fn()}
      onStop={vi.fn()}
      onAcceptAll={vi.fn()}
      onRejectRemaining={vi.fn()}
      onAudit={vi.fn()}
      auditRunning={false}
    />,
  )
}

describe('SetupHeader', () => {
  it('prioritizes Accept all in the wrapping action group', () => {
    renderHeader(null)
    const accept = screen.getByRole('button', { name: 'Accept all 5' })
    const group = accept.parentElement!
    expect(group).toHaveClass('flex-wrap', 'ml-auto')
    expect(group.firstElementChild).toBe(accept)
    expect(accept).toHaveClass('order-4')
    expect(screen.getByRole('button', { name: 'Rescan' })).toHaveClass('order-1')
    expect(screen.getByRole('button', { name: 'Ask declined terms again' })).toHaveClass('order-2')
    expect(screen.getByRole('button', { name: 'Reject remaining' })).toHaveClass('order-3')
  })

  it('SetupHeader shows Scan when empty, the counts line, and Accept all N', async () => {
    const onRun = vi.fn()
    const onAcceptAll = vi.fn()
    const onRejectRemaining = vi.fn()
    const job = prepareJob({
      status: 'done',
      summary: { asked: 200, candidates: 640 },
    })

    const { rerender } = render(
      <SetupHeader
        job={job}
        pendingCount={5}
        acceptAllCount={5}
        hasProposals={false}
        busy={false}
        onRun={onRun}
        onRunDeclined={vi.fn()}
        onStop={vi.fn()}
        onAcceptAll={onAcceptAll}
        onRejectRemaining={onRejectRemaining}
        onAudit={vi.fn()}
        auditRunning={false}
      />,
    )

    // Heading "Reference"
    expect(screen.getByRole('heading', { name: 'Reference' })).toBeInTheDocument()

    // Scan button when !hasProposals
    const runBtn = screen.getByRole('button', { name: 'Scan' })
    expect(runBtn).toBeInTheDocument()

    // Counts line
    expect(screen.getByText(/: 200 of 640 terms checked$/)).toBeInTheDocument()

    // Accept all 5 button
    const acceptAllBtn = screen.getByRole('button', { name: 'Accept all 5' })
    expect(acceptAllBtn).toBeInTheDocument()

    // Reject remaining button
    const rejectRemainingBtn = screen.getByRole('button', { name: 'Reject remaining' })
    expect(rejectRemainingBtn).toBeInTheDocument()

    await userEvent.click(runBtn)
    expect(onRun).toHaveBeenCalled()

    await userEvent.click(acceptAllBtn)
    expect(onAcceptAll).toHaveBeenCalled()

    await userEvent.click(rejectRemainingBtn)
    expect(onRejectRemaining).toHaveBeenCalled()

    // When hasProposals is true -> "Rescan"
    rerender(
      <SetupHeader
        job={job}
        pendingCount={5}
        acceptAllCount={5}
        hasProposals={true}
        busy={false}
        onRun={onRun}
        onRunDeclined={vi.fn()}
        onStop={vi.fn()}
        onAcceptAll={onAcceptAll}
        onRejectRemaining={onRejectRemaining}
        onAudit={vi.fn()}
        auditRunning={false}
      />,
    )
    expect(screen.getByRole('button', { name: 'Rescan' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Scan' })).toBeNull()
  })

  it('SetupHeader shows progress and Stop while the job runs, and no failure text', async () => {
    const onStop = vi.fn()
    const job = prepareJob({
      status: 'running',
      chunks_done: 2,
      chunks_total: 10,
      error: 'Network timeout',
    })

    render(
      <SetupHeader
        job={job}
        pendingCount={5}
        acceptAllCount={5}
        hasProposals={true}
        busy={false}
        onRun={vi.fn()}
        onRunDeclined={vi.fn()}
        onStop={onStop}
        onAcceptAll={vi.fn()}
        onRejectRemaining={vi.fn()}
        onAudit={vi.fn()}
        auditRunning={false}
      />,
    )

    // Shows progress
    expect(screen.getByText('Batch 2 of 10')).toBeInTheDocument()

    // Stop button
    const stopBtn = screen.getByRole('button', { name: 'Stop' })
    expect(stopBtn).toBeInTheDocument()

    // A running job shows no error line, even with a stale error set
    expect(screen.queryByText(/stopped/)).toBeNull()
    expect(screen.queryByText(/Network timeout/)).toBeNull()
    expect(screen.queryByRole('alert')).toBeNull()

    // The other action buttons are disabled
    expect(screen.getByRole('button', { name: 'Reject remaining' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Accept all 5' })).toBeDisabled()

    await userEvent.click(stopBtn)
    expect(onStop).toHaveBeenCalled()
  })

  it('SetupHeader offers Ask declined terms again next to Rescan, and it does not start a plain run', async () => {
    const onRun = vi.fn()
    const onRunDeclined = vi.fn()
    render(
      <SetupHeader
        job={prepareJob({ status: 'done' })}
        pendingCount={5}
        acceptAllCount={5}
        hasProposals={true}
        busy={false}
        onRun={onRun}
        onRunDeclined={onRunDeclined}
        onStop={vi.fn()}
        onAcceptAll={vi.fn()}
        onRejectRemaining={vi.fn()}
        onAudit={vi.fn()}
        auditRunning={false}
      />,
    )

    expect(screen.getByRole('button', { name: 'Rescan' })).toBeEnabled()
    const declinedBtn = screen.getByRole('button', { name: 'Ask declined terms again' })
    expect(declinedBtn).toBeEnabled()
    expect(declinedBtn).toHaveAttribute('title', 'Ask about terms the agent declined before')

    await userEvent.click(declinedBtn)
    expect(onRunDeclined).toHaveBeenCalledTimes(1)
    expect(onRun).not.toHaveBeenCalled()
  })

  it('SetupHeader leaves out Ask declined terms again on the empty state', () => {
    render(
      <SetupHeader
        job={null}
        pendingCount={0}
        acceptAllCount={0}
        hasProposals={false}
        busy={false}
        onRun={vi.fn()}
        onRunDeclined={vi.fn()}
        onStop={vi.fn()}
        onAcceptAll={vi.fn()}
        onRejectRemaining={vi.fn()}
        onAudit={vi.fn()}
        auditRunning={false}
      />,
    )

    expect(screen.getByRole('button', { name: 'Scan' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Ask declined terms again' })).toBeNull()
  })

  it('SetupHeader offers Ask declined terms again after a run that proposed nothing', () => {
    render(
      <SetupHeader
        job={prepareJob({ status: 'done', summary: { candidates: 38, asked: 38, proposed: 0, declined: 38 } })}
        pendingCount={0}
        acceptAllCount={0}
        hasProposals={false}
        busy={false}
        onRun={vi.fn()}
        onRunDeclined={vi.fn()}
        onStop={vi.fn()}
        onAcceptAll={vi.fn()}
        onRejectRemaining={vi.fn()}
        onAudit={vi.fn()}
        auditRunning={false}
      />,
    )

    expect(screen.getByRole('button', { name: 'Ask declined terms again' })).toBeEnabled()
  })

  it('SetupHeader disables Ask declined terms again while a job is queued or running, or while busy', () => {
    const { unmount } = renderHeader(prepareJob({ status: 'queued' }))
    expect(screen.getByRole('button', { name: 'Ask declined terms again' })).toBeDisabled()
    unmount()

    const { unmount: unmountRunning } = renderHeader(prepareJob({ status: 'running' }))
    expect(screen.getByRole('button', { name: 'Ask declined terms again' })).toBeDisabled()
    unmountRunning()

    render(
      <SetupHeader
        job={prepareJob({ status: 'done' })}
        pendingCount={5}
        acceptAllCount={5}
        hasProposals={true}
        busy={true}
        onRun={vi.fn()}
        onRunDeclined={vi.fn()}
        onStop={vi.fn()}
        onAcceptAll={vi.fn()}
        onRejectRemaining={vi.fn()}
        onAudit={vi.fn()}
        auditRunning={false}
      />,
    )
    expect(screen.getByRole('button', { name: 'Ask declined terms again' })).toBeDisabled()
  })

  it('SetupHeader shows the stopped text for a failed or cancelled job', () => {
    const { unmount } = renderHeader(prepareJob({ status: 'failed', error: 'Network timeout' }))
    expect(screen.getByRole('alert')).toHaveTextContent('The last run stopped: Network timeout')
    unmount()

    renderHeader(prepareJob({ status: 'cancelled', error: 'Stopped by the owner' }))
    expect(screen.getByRole('alert')).toHaveTextContent('The last run stopped: Stopped by the owner')
  })

  it('SetupHeader says some batches failed for a done_with_errors job', () => {
    renderHeader(prepareJob({ status: 'done_with_errors', error: '2 batches failed' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Some batches failed: 2 batches failed')
    expect(screen.queryByText(/stopped/)).toBeNull()
  })

  it('SetupHeader shows no error line for a queued job or a job without an error', () => {
    const { unmount } = renderHeader(prepareJob({ status: 'queued', error: 'old' }))
    expect(screen.queryByRole('alert')).toBeNull()
    unmount()

    renderHeader(prepareJob({ status: 'done', error: null }))
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('SetupHeader shows when the last run finished with its proposed, declined and checked counts', () => {
    const finished = '2026-10-26T14:02:00Z'
    renderHeader(
      prepareJob({
        status: 'done',
        started_at: '2026-10-20T08:00:00Z',
        finished_at: finished,
        summary: { proposed: 22, declined: 158, asked: 200, candidates: 266 },
      }),
    )
    expect(
      screen.getByText(
        `Last run ${formatStarted(finished)}: 22 proposed, 158 declined, 200 of 266 terms checked`,
      ),
    ).toBeInTheDocument()
  })

  it('SetupHeader falls back to the start time when the last run has no finish time', () => {
    const started = '2026-10-20T08:00:00Z'
    renderHeader(
      prepareJob({
        status: 'failed',
        started_at: started,
        finished_at: null,
        summary: { proposed: 3 },
      }),
    )
    expect(screen.getByText(`Last run ${formatStarted(started)}: 3 proposed`)).toBeInTheDocument()
  })

  it('SetupHeader leaves out any count that is missing and keeps a zero', () => {
    const finished = '2026-10-26T14:02:00Z'
    renderHeader(
      prepareJob({
        status: 'done',
        finished_at: finished,
        summary: { proposed: 0, asked: 200 },
      }),
    )
    // declined is missing, and "terms checked" needs both asked and candidates
    expect(screen.getByText(`Last run ${formatStarted(finished)}: 0 proposed`)).toBeInTheDocument()
    expect(screen.queryByText(/\d+ declined/)).toBeNull()
    expect(screen.queryByText(/terms checked/)).toBeNull()
  })

  it('SetupHeader says nothing about terms checked when the run had no glossary candidates', () => {
    const finished = '2026-10-26T14:02:00Z'
    renderHeader(
      prepareJob({
        status: 'done',
        finished_at: finished,
        summary: { candidates: 0, asked: 0, proposed: 1, declined: 0 },
      }),
    )
    // a run that only asked about speakers or the style guide has no terms to count
    expect(screen.getByText(`Last run ${formatStarted(finished)}: 1 proposed, 0 declined`)).toBeInTheDocument()
    expect(screen.queryByText(/terms checked/)).toBeNull()
  })

  it('SetupHeader shows Starting instead of Batch 0 of 0 while the job has no batches yet', () => {
    const { unmount } = renderHeader(
      prepareJob({ status: 'queued', chunks_done: 0, chunks_total: 0 }),
    )
    expect(screen.getByText('Starting')).toBeInTheDocument()
    expect(screen.queryByText(/Batch/)).toBeNull()
    unmount()

    renderHeader(prepareJob({ status: 'running', chunks_done: 0, chunks_total: 0 }))
    expect(screen.getByText('Starting')).toBeInTheDocument()
  })

  it('SetupHeader labels Accept all with acceptAllCount and lets Reject remaining use pendingCount', () => {
    const { rerender } = render(
      <SetupHeader
        job={null}
        pendingCount={5}
        acceptAllCount={3}
        hasProposals={true}
        busy={false}
        onRun={vi.fn()}
        onRunDeclined={vi.fn()}
        onStop={vi.fn()}
        onAcceptAll={vi.fn()}
        onRejectRemaining={vi.fn()}
        onAudit={vi.fn()}
        auditRunning={false}
      />,
    )

    expect(screen.getByRole('button', { name: 'Accept all 3' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Reject remaining' })).toBeEnabled()

    rerender(
      <SetupHeader
        job={null}
        pendingCount={5}
        acceptAllCount={0}
        hasProposals={true}
        busy={false}
        onRun={vi.fn()}
        onRunDeclined={vi.fn()}
        onStop={vi.fn()}
        onAcceptAll={vi.fn()}
        onRejectRemaining={vi.fn()}
        onAudit={vi.fn()}
        auditRunning={false}
      />,
    )
    expect(screen.getByRole('button', { name: 'Accept all 0' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Reject remaining' })).toBeEnabled()

    rerender(
      <SetupHeader
        job={null}
        pendingCount={0}
        acceptAllCount={0}
        hasProposals={true}
        busy={false}
        onRun={vi.fn()}
        onRunDeclined={vi.fn()}
        onStop={vi.fn()}
        onAcceptAll={vi.fn()}
        onRejectRemaining={vi.fn()}
        onAudit={vi.fn()}
        auditRunning={false}
      />,
    )
    expect(screen.getByRole('button', { name: 'Accept all 0' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Reject remaining' })).toBeDisabled()
  })

  it('names the runner the job ran with', () => {
    renderHeader(prepareJob({ runner: { name: 'agy-gemini-high', model: 'gemini-3.8-flash' } }))
    expect(screen.getByText(/with agy-gemini-high/)).toBeInTheDocument()
  })

  it('shows the counts alone when the job recorded no runner', () => {
    renderHeader(prepareJob({ runner: {} }))
    expect(screen.queryByText(/^with /)).not.toBeInTheDocument()
    expect(screen.getByText(/1 proposed/)).toBeInTheDocument()
  })

  it('SetupHeader shows the judge counts of the last scan, leaving out zero parts but asked', () => {
    const props = { pendingCount: 0, acceptAllCount: 0, hasProposals: true, busy: false, onRun: vi.fn(), onRunDeclined: vi.fn(), onStop: vi.fn(), onAcceptAll: vi.fn(), onRejectRemaining: vi.fn(), onAudit: vi.fn(), auditRunning: false }
    const judge = { asked: 8, accepted: 6, edited: 0, flagged: 2, failed: 0 }
    const { unmount } = render(<SetupHeader {...props} job={prepareJob({ status: 'done', summary: { proposed: 8, judge } })} />)
    expect(screen.getByText(/Judge: 8 asked, 6 accepted, 2 flagged/)).toBeInTheDocument()
    unmount()
    render(<SetupHeader {...props} job={prepareJob({ status: 'done', summary: { proposed: 8 } })} />)
    expect(screen.queryByText(/Judge/)).toBeNull()
  })

  it('shows Audit terms beside Rescan and calls onAudit', async () => {
    const onAudit = vi.fn()
    render(
      <SetupHeader
        job={null} pendingCount={0} acceptAllCount={0} hasProposals busy={false}
        onRun={vi.fn()} onRunDeclined={vi.fn()} onStop={vi.fn()} onAcceptAll={vi.fn()} onRejectRemaining={vi.fn()}
        onAudit={onAudit} auditRunning={false}
      />,
    )
    const audit = screen.getByRole('button', { name: 'Audit terms' })
    expect(audit).toHaveAttribute('title', 'Find names rendered more than one way in the translated lines')
    expect(audit.parentElement).toBe(screen.getByRole('button', { name: 'Rescan' }).parentElement)
    await userEvent.click(audit)
    expect(onAudit).toHaveBeenCalledTimes(1)
  })

  it('disables Audit terms while the scan or the audit runs, and Rescan while the audit runs', () => {
    const props = { pendingCount: 0, acceptAllCount: 0, hasProposals: true, busy: false, onRun: vi.fn(), onRunDeclined: vi.fn(), onStop: vi.fn(), onAcceptAll: vi.fn(), onRejectRemaining: vi.fn(), onAudit: vi.fn() }
    const { unmount } = render(<SetupHeader {...props} job={prepareJob({ status: 'running' })} auditRunning={false} />)
    expect(screen.getByRole('button', { name: 'Audit terms' })).toBeDisabled()
    unmount()
    const second = render(<SetupHeader {...props} job={prepareJob({ status: 'done' })} auditRunning />)
    const auditing = screen.getByRole('button', { name: 'Auditing terms' })
    expect(auditing).toBeDisabled()
    expect(within(auditing).getByTestId('button-spinner')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Rescan' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Ask declined terms again' })).toBeDisabled()
    second.unmount()
    render(<SetupHeader {...props} job={prepareJob({ status: 'done' })} auditRunning={false} busy />)
    expect(screen.getByRole('button', { name: 'Audit terms' })).toBeDisabled()
  })
})
