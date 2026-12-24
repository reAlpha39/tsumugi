import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '../../services/api'
import type { JobQuota } from '../../types'
import type { RunStatus } from './useRunStatus'
import { QuotaDialog } from './QuotaDialog'

const quota: JobQuota = {
  runner: 'agy-gemini-medium',
  resets_at: '2026-11-07T07:32:00Z',
  fallback: 'deepseek-4-1-1017',
  decided: null,
}
const status = (overrides: Partial<RunStatus> = {}): RunStatus => ({
  state: 'running', stage: '', processed: 0, total: 0, jobId: 12, quota, ...overrides,
})
const renderAt = (s = status(), now = () => new Date('2026-11-07T07:11:00Z')) =>
  render(<QuotaDialog slug="s" status={s} now={now} />)

describe('QuotaDialog', () => {
  beforeEach(() => vi.restoreAllMocks())

  it('shows the open question with its countdown on any page', () => {
    renderAt()
    expect(screen.getByRole('status')).toHaveTextContent(/agy-gemini-medium has reached its quota\. It resets at \d\d:\d\d \(in 21 min\)\. The run is waiting\./)
  })

  it.each([
    ['Keep waiting', 'wait'],
    ['Use deepseek-4-1-1017 until then', 'fallback'],
  ] as const)('%s sends its choice', async (label, choice) => {
    const answer = vi.spyOn(api, 'answerQuota').mockResolvedValue({} as never)
    renderAt()
    await userEvent.click(screen.getByRole('button', { name: label }))
    expect(answer).toHaveBeenCalledWith('s', 12, choice)
  })

  it('keeps the question while the run is pausing, not while it is stopping', () => {
    const { rerender } = renderAt(status({ state: 'pausing' }))
    expect(screen.getByRole('button', { name: 'Keep waiting' })).toBeInTheDocument()
    rerender(<QuotaDialog slug="s" status={status({ state: 'stopping' })} />)
    expect(screen.queryByRole('status')).toBeNull()
  })

  it('omits fallback choice when no fallback is configured', () => {
    renderAt(status({ quota: { ...quota, fallback: null } }))
    expect(screen.getByRole('button', { name: 'Keep waiting' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Use .* until then/ })).toBeNull()
  })

  it('shows a decided fallback without buttons', () => {
    renderAt(status({ quota: { ...quota, decided: 'fallback' } }))
    expect(screen.getByRole('status')).toHaveTextContent(/Lines go to deepseek-4-1-1017 until \d\d:\d\d/)
    expect(screen.queryByRole('button')).toBeNull()
  })

  it('shows a decided wait without buttons', () => {
    renderAt(status({ quota: { ...quota, decided: 'wait' } }))
    expect(screen.getByRole('status')).toHaveTextContent('The run is waiting.')
    expect(screen.queryByRole('button')).toBeNull()
  })

  it('clears an answer error when the question closes and reopens', async () => {
    vi.spyOn(api, 'answerQuota').mockRejectedValue(new api.ApiError(409, { detail: 'no open quota question' }))
    const now = () => new Date('2026-11-07T07:11:00Z')
    const { rerender } = renderAt(status(), now)
    await userEvent.click(screen.getByRole('button', { name: 'Keep waiting' }))
    expect(await screen.findByText('no open quota question')).toBeInTheDocument()
    rerender(<QuotaDialog slug="s" status={status({ quota: null })} now={now} />)
    rerender(<QuotaDialog slug="s" status={status()} now={now} />)
    expect(screen.queryByText('no open quota question')).toBeNull()
  })

  it('clears an answer error when a different question arrives', async () => {
    vi.spyOn(api, 'answerQuota').mockRejectedValue(new api.ApiError(409, { detail: 'no open quota question' }))
    const now = () => new Date('2026-11-07T07:11:00Z')
    const { rerender } = renderAt(status(), now)
    await userEvent.click(screen.getByRole('button', { name: 'Keep waiting' }))
    expect(await screen.findByText('no open quota question')).toBeInTheDocument()
    rerender(<QuotaDialog slug="s" status={status({ quota: { ...quota, resets_at: '2026-11-07T07:45:00Z' } })} now={now} />)
    expect(screen.queryByText('no open quota question')).toBeNull()
  })

  it('closes when the quota question closes', () => {
    const { rerender } = renderAt()
    rerender(<QuotaDialog slug="s" status={status({ quota: null })} now={() => new Date('2026-11-07T07:11:00Z')} />)
    expect(screen.queryByRole('status')).toBeNull()
  })

  it('shows a 409 message in the card', async () => {
    vi.spyOn(api, 'answerQuota').mockRejectedValue(new api.ApiError(409, { detail: 'no open quota question' }))
    renderAt()
    await userEvent.click(screen.getByRole('button', { name: 'Keep waiting' }))
    expect(await screen.findByText('no open quota question')).toBeInTheDocument()
  })

  it('renders nothing after reset, including an answered quota', () => {
    renderAt(status({ quota: { ...quota, decided: 'fallback' } }), () => new Date('2026-11-07T07:32:01Z'))
    expect(screen.queryByRole('status')).toBeNull()
  })

  it('disappears at reset between countdown updates', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-11-07T07:11:00Z'))
    try {
      renderAt(status({ quota: { ...quota, resets_at: '2026-11-07T07:11:05Z' } }), () => new Date())
      expect(screen.getByRole('status')).toBeInTheDocument()
      act(() => { vi.advanceTimersByTime(5000) })
      expect(screen.queryByRole('status')).toBeNull()
    } finally {
      vi.useRealTimers()
    }
  })

  it('rounds a 30 second remainder up to one minute', () => {
    renderAt(status({ quota: { ...quota, resets_at: '2026-11-07T07:11:30Z' } }), () => new Date('2026-11-07T07:11:00Z'))
    expect(screen.getByRole('status')).toHaveTextContent('(in 1 min)')
  })

  it('does not move focus when it appears', () => {
    const input = document.createElement('input')
    document.body.append(input)
    input.focus()
    renderAt()
    expect(document.activeElement).toBe(input)
    input.remove()
  })
})
