import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '../../services/api'
import { ApiError } from '../../services/api'
import { job } from '../../test/factories'
import type { JobOut } from '../../types'
import { runStatusOf, useRunStatus } from './useRunStatus'

describe('runStatusOf', () => {
  it('maps null to idle with empty stage and zero counts', () => {
    expect(runStatusOf(null)).toEqual({
      state: 'idle',
      stage: '',
      processed: 0,
      total: 0,
    })
  })

  it('maps queued and running to running', () => {
    expect(runStatusOf(job({ status: 'running' })).state).toBe('running')
    expect(runStatusOf(job({ status: 'queued' })).state).toBe('running')
  })

  it('maps paused to paused', () => {
    expect(runStatusOf(job({ status: 'paused' })).state).toBe('paused')
  })

  it('carries the job id and quota', () => {
    const quota = { runner: 'agy-gemini-medium', resets_at: '2026-11-07T07:32:00Z', fallback: 'deepseek-4-1-1017', decided: null }
    expect(runStatusOf(job({ id: 12, quota }))).toMatchObject({ jobId: 12, quota })
  })

  it('maps done, done_with_errors, failed, and cancelled to idle', () => {
    expect(runStatusOf(job({ status: 'done' })).state).toBe('idle')
    expect(runStatusOf(job({ status: 'done_with_errors' })).state).toBe('idle')
    expect(runStatusOf(job({ status: 'failed' })).state).toBe('idle')
    expect(runStatusOf(job({ status: 'cancelled', finished_at: '2026-10-22T00:01:00Z' })).state).toBe('idle')
  })

  it('says pausing and stopping until the last calls have ended', () => {
    expect(runStatusOf(job({ status: 'paused', pausing: true })).state).toBe('pausing')
    expect(runStatusOf(job({ status: 'cancelled', finished_at: null })).state).toBe('stopping')
  })

  it('sums total lines from job files', () => {
    const res = runStatusOf(
      job({
        files: [
          { path: 'a.ks', total: 1000, processed: 500 },
          { path: 'b.ks', total: 2580, processed: 920 },
        ],
      }),
    )
    expect(res.total).toBe(3580)
  })

  it('gets processed lines from job stats and stage from job stage', () => {
    const res = runStatusOf(
      job({
        stage: 'draft',
        stats: {
          lines_processed: 1420,
          accepted: 1400,
          retries: 2,
          tokens_in: null,
          tokens_out: null,
          avg_latency_ms: null,
        },
      }),
    )
    expect(res.processed).toBe(1420)
    expect(res.stage).toBe('draft')
  })

  it('uses current stage label and counts when both exist', () => {
    const res = runStatusOf(
      job({
        status: 'running',
        stages: [
          { key: 'draft', label: 'Draft', state: 'done', done: 100, total: 100 },
          { key: 'review', label: 'Review', state: 'current', done: 10, total: 50 },
        ],
      }),
    )
    expect(res.stage).toBe('Review')
    expect(res.processed).toBe(10)
    expect(res.total).toBe(50)
  })

  describe('figures come only from the current stage', () => {
    // A Draft's figures (1,420 of 3,580 from the files and stats) that no other stage may borrow.
    const draftFigures = {
      files: [{ path: 'a.ks', total: 3580, processed: 1420 }],
      stats: {
        lines_processed: 1420,
        accepted: 0,
        retries: 0,
        tokens_in: null,
        tokens_out: null,
        avg_latency_ms: null,
      },
    }

    it('Review shows its own counts', () => {
      const res = runStatusOf(
        job({
          ...draftFigures,
          stages: [
            { key: 'draft', label: 'Draft', state: 'done', done: 3580, total: 3580 },
            { key: 'review', label: 'Review', state: 'current', done: 10, total: 50 },
          ],
        }),
      )
      expect(res).toMatchObject({ stage: 'Review', processed: 10, total: 50 })
    })

    it('Auto-fix shows its own counts', () => {
      const res = runStatusOf(
        job({
          ...draftFigures,
          stages: [
            { key: 'draft', label: 'Draft', state: 'done', done: 3580, total: 3580 },
            { key: 'qc', label: 'QC', state: 'done', done: 3580, total: null },
            { key: 'autofix', label: 'Auto-fix', state: 'current', done: 4, total: 9 },
          ],
        }),
      )
      expect(res).toMatchObject({ stage: 'Auto-fix', processed: 4, total: 9 })
    })

    it('Review with no total yet shows no count, not the Draft figures', () => {
      const res = runStatusOf(
        job({
          ...draftFigures,
          stages: [
            { key: 'draft', label: 'Draft', state: 'done', done: 3580, total: 3580 },
            { key: 'review', label: 'Review', state: 'current', done: 0, total: null },
          ],
        }),
      )
      expect(res).toMatchObject({ stage: 'Review', processed: 0, total: 0 })
    })

    it('Fluency shows its own counts', () => {
      const res = runStatusOf(
        job({
          ...draftFigures,
          status: 'running',
          stages: [
            { key: 'draft', label: 'Draft', state: 'done', done: 3580, total: 3580 },
            { key: 'fluency', label: 'Fluency', state: 'current', done: 30, total: 86 },
          ],
        }),
      )
      expect(res).toMatchObject({ state: 'running', stage: 'Fluency', processed: 30, total: 86 })
    })

    it('Escalate shows its own counts', () => {
      const res = runStatusOf(
        job({
          ...draftFigures,
          status: 'running',
          stages: [
            { key: 'draft', label: 'Draft', state: 'done', done: 3580, total: 3580 },
            { key: 'escalate', label: 'Escalate', state: 'current', done: 3, total: 5 },
          ],
        }),
      )
      expect(res).toMatchObject({ state: 'running', stage: 'Escalate', processed: 3, total: 5 })
    })

    it('Re-review has no done count, so it shows no count, not the Draft figures', () => {
      const res = runStatusOf(
        job({
          ...draftFigures,
          stages: [
            { key: 'draft', label: 'Draft', state: 'done', done: 3580, total: 3580 },
            { key: 'autofix', label: 'Auto-fix', state: 'done', done: 9, total: 9 },
            { key: 'rereview', label: 'Re-review', state: 'current', done: null, total: 2 },
          ],
        }),
      )
      expect(res).toMatchObject({ state: 'running', stage: 'Re-review', processed: 0, total: 0 })
    })

    it('QC has no total, so it shows no count, not the Draft figures', () => {
      const res = runStatusOf(
        job({
          ...draftFigures,
          stages: [
            { key: 'draft', label: 'Draft', state: 'done', done: 3580, total: 3580 },
            { key: 'qc', label: 'QC', state: 'current', done: 50, total: null },
          ],
        }),
      )
      expect(res).toMatchObject({ stage: 'QC', processed: 0, total: 0 })
    })

    it('an empty stages list keeps the old figures and the job stage', () => {
      const res = runStatusOf(job({ ...draftFigures, stage: 'draft', stages: [] }))
      expect(res).toMatchObject({ stage: 'draft', processed: 1420, total: 3580 })
    })

    it('stages with none current keep the old figures and the job stage', () => {
      const res = runStatusOf(
        job({
          ...draftFigures,
          stage: 'draft',
          stages: [{ key: 'draft', label: 'Draft', state: 'waiting', done: 0, total: 10 }],
        }),
      )
      expect(res).toMatchObject({ stage: 'draft', processed: 1420, total: 3580 })
    })
  })
})

describe('useRunStatus', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.restoreAllMocks()
    vi.useRealTimers()
  })

  it('starts unknown then running after the read resolves', async () => {
    let resolveJob!: (j: JobOut) => void
    const promise = new Promise<JobOut>((res) => {
      resolveJob = res
    })
    vi.spyOn(api, 'getLatestJob').mockReturnValue(promise)

    const { result } = renderHook(() => useRunStatus('s'))
    expect(result.current).toEqual({
      state: 'unknown',
      stage: '',
      processed: 0,
      total: 0,
    })

    await act(async () => {
      resolveJob(
        job({
          status: 'running',
          stage: 'draft',
          stats: {
            lines_processed: 10,
            accepted: 8,
            retries: 0,
            tokens_in: null,
            tokens_out: null,
            avg_latency_ms: null,
          },
          files: [{ path: 'f', total: 50, processed: 10 }],
        }),
      )
    })

    expect(result.current).toEqual({
      state: 'running',
      stage: 'draft',
      processed: 10,
      total: 50,
      jobId: 1,
      quota: null,
    })
  })

  it('polls again after pollMs while running', async () => {
    const spy = vi.spyOn(api, 'getLatestJob').mockResolvedValue(job({ status: 'running' }))

    renderHook(() => useRunStatus('s', undefined, 3000))
    await act(async () => {})
    expect(spy).toHaveBeenCalledTimes(1)

    await act(async () => {
      vi.advanceTimersByTime(3000)
    })
    expect(spy).toHaveBeenCalledTimes(2)
  })

  it.each(['done', 'missing'] as const)('stops reading after %s, and a new key finds a later run', async (initial) => {
    const spy = vi.spyOn(api, 'getLatestJob')
    if (initial === 'missing') spy.mockRejectedValueOnce(new ApiError(404, null))
    else spy.mockResolvedValueOnce(job({ status: 'done' }))
    spy.mockResolvedValue(job({ status: 'running', quota: { runner: 'r', resets_at: '2026-11-07T07:32:00Z', fallback: null, decided: null } }))
    const { result, rerender } = renderHook(({ k }) => useRunStatus('s', k, 3000), { initialProps: { k: 'a' } })
    await act(async () => {})
    expect(result.current.state).toBe('idle')
    await act(async () => { vi.advanceTimersByTime(30_000) })
    expect(spy).toHaveBeenCalledTimes(1)
    expect(vi.getTimerCount()).toBe(0)

    rerender({ k: 'b' })
    await act(async () => {})
    expect(result.current.state).toBe('running')
    expect(result.current.quota?.runner).toBe('r')
    await act(async () => { vi.advanceTimersByTime(3000) })
    expect(spy).toHaveBeenCalledTimes(3) // a live run is read on the timer again
  })

  describe('while the tab is hidden', () => {
    let visibility: DocumentVisibilityState
    beforeEach(() => {
      visibility = 'visible'
      vi.spyOn(document, 'visibilityState', 'get').mockImplementation(() => visibility)
    })
    const show = (state: DocumentVisibilityState) => {
      visibility = state
      document.dispatchEvent(new Event('visibilitychange'))
    }

    it('reads nothing, and reads at once when the tab is shown again', async () => {
      const spy = vi.spyOn(api, 'getLatestJob').mockResolvedValue(job({ status: 'running' }))
      renderHook(() => useRunStatus('s', undefined, 3000))
      await act(async () => {})
      expect(spy).toHaveBeenCalledTimes(1)

      await act(async () => { show('hidden') })
      await act(async () => { vi.advanceTimersByTime(30_000) })
      expect(spy).toHaveBeenCalledTimes(1)

      await act(async () => { show('visible') })
      expect(spy).toHaveBeenCalledTimes(2)
    })

    it('an idle project is read once more when the tab is shown, so a run started elsewhere shows', async () => {
      const spy = vi.spyOn(api, 'getLatestJob').mockResolvedValueOnce(job({ status: 'done' })).mockResolvedValue(job({ status: 'running' }))
      const { result } = renderHook(() => useRunStatus('s', undefined, 3000))
      await act(async () => {})
      expect(result.current.state).toBe('idle')

      await act(async () => { show('hidden') })
      await act(async () => { show('visible') })
      expect(spy).toHaveBeenCalledTimes(2)
      expect(result.current.state).toBe('running')
    })
  })

  it('recovers from a transient read failure', async () => {
    vi.spyOn(api, 'getLatestJob').mockRejectedValueOnce(new Error('Network failure')).mockResolvedValueOnce(job({ status: 'running' }))
    const { result } = renderHook(() => useRunStatus('s', undefined, 3000))
    await act(async () => {})
    expect(result.current.state).toBe('unknown')
    await act(async () => { vi.advanceTimersByTime(3000) })
    expect(result.current.state).toBe('running')
  })

  it('reads again when key changes', async () => {
    const spy = vi.spyOn(api, 'getLatestJob').mockResolvedValue(job({ status: 'done' }))

    const { rerender } = renderHook(({ key }) => useRunStatus('s', key, 3000), {
      initialProps: { key: 'a' },
    })
    await act(async () => {})
    expect(spy).toHaveBeenCalledTimes(1)

    rerender({ key: 'b' })
    await act(async () => {})
    expect(spy).toHaveBeenCalledTimes(2)
  })

  it('ignores the late response of the old slug when slug changes', async () => {
    let resolve1!: (j: JobOut) => void
    let resolve2!: (j: JobOut) => void
    const p1 = new Promise<JobOut>((r) => {
      resolve1 = r
    })
    const p2 = new Promise<JobOut>((r) => {
      resolve2 = r
    })

    const spy = vi.spyOn(api, 'getLatestJob').mockImplementation((slug) => {
      if (slug === 's1') return p1
      if (slug === 's2') return p2
      return Promise.reject(new Error(`unexpected slug: ${slug}`))
    })

    const { result, rerender } = renderHook(({ slug }) => useRunStatus(slug), {
      initialProps: { slug: 's1' },
    })
    expect(spy).toHaveBeenCalledWith('s1')

    rerender({ slug: 's2' })
    expect(spy).toHaveBeenCalledWith('s2')

    // Resolve s1 late with an old stage
    await act(async () => {
      resolve1(job({ status: 'running', stage: 'old_stage' }))
    })
    expect(result.current.stage).not.toBe('old_stage')

    // Resolve s2 with new stage
    await act(async () => {
      resolve2(job({ status: 'paused', stage: 'new_stage' }))
    })
    expect(result.current.state).toBe('paused')
    expect(result.current.stage).toBe('new_stage')
  })

  it('leaves zero timers after unmount', async () => {
    vi.spyOn(api, 'getLatestJob').mockResolvedValue(job({ status: 'running' }))

    const { unmount } = renderHook(() => useRunStatus('s', undefined, 3000))
    await act(async () => {})
    expect(vi.getTimerCount()).toBe(1)

    unmount()
    expect(vi.getTimerCount()).toBe(0)
  })
})
