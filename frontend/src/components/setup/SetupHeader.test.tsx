import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { prepareJob } from '../../test/factories'
import { SetupHeader } from './SetupHeader'

describe('SetupHeader', () => {
  it('SetupHeader shows Run prepare when empty, the counts line, and Accept all N', async () => {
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
        hasProposals={false}
        busy={false}
        onRun={onRun}
        onStop={vi.fn()}
        onAcceptAll={onAcceptAll}
        onRejectRemaining={onRejectRemaining}
      />,
    )

    // Heading "Setup"
    expect(screen.getByRole('heading', { name: 'Setup' })).toBeInTheDocument()

    // Run prepare button when !hasProposals
    const runBtn = screen.getByRole('button', { name: 'Run prepare' })
    expect(runBtn).toBeInTheDocument()

    // Counts line
    expect(screen.getByText('200 of 640 terms checked')).toBeInTheDocument()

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

    // When hasProposals is true -> "Run prepare again"
    rerender(
      <SetupHeader
        job={job}
        pendingCount={5}
        hasProposals={true}
        busy={false}
        onRun={onRun}
        onStop={vi.fn()}
        onAcceptAll={onAcceptAll}
        onRejectRemaining={onRejectRemaining}
      />,
    )
    expect(screen.getByRole('button', { name: 'Run prepare again' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Run prepare' })).toBeNull()
  })

  it('SetupHeader shows progress and Stop while the job runs, and the failure text', async () => {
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
        hasProposals={true}
        busy={false}
        onRun={vi.fn()}
        onStop={onStop}
        onAcceptAll={vi.fn()}
        onRejectRemaining={vi.fn()}
      />,
    )

    // Shows progress
    expect(screen.getByText('Batch 2 of 10')).toBeInTheDocument()

    // Stop button
    const stopBtn = screen.getByRole('button', { name: 'Stop' })
    expect(stopBtn).toBeInTheDocument()

    // Failure text
    expect(screen.getByText('The last run stopped: Network timeout')).toBeInTheDocument()

    // The other action buttons are disabled
    expect(screen.getByRole('button', { name: 'Reject remaining' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Accept all 5' })).toBeDisabled()

    await userEvent.click(stopBtn)
    expect(onStop).toHaveBeenCalled()
  })
})
