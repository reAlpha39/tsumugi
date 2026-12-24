import { useEffect, useState } from 'react'
import { ApiError, getLatestJob } from '../../services/api'
import type { JobOut, JobQuota } from '../../types'
import { batchWait, currentStage, type BatchWait } from '../run/stages'

export interface RunStatus {
  state: 'idle' | 'running' | 'pausing' | 'paused' | 'stopping' | 'unknown'
  stage: string
  processed: number
  total: number
  jobId?: number
  quota?: JobQuota | null
  /** Draft is waiting for its batches (set only then). */
  batch?: BatchWait
}

export function runStatusOf(job: JobOut | null): RunStatus {
  if (!job) {
    return { state: 'idle', stage: '', processed: 0, total: 0 }
  }

  const current = currentStage(job)

  // With a current stage the card shows that stage's own figures, or none (0 of 0); another stage's, or the
  // Draft's, would be wrong for it. The old whole-run figures stay only for a job with no stages or none current.
  let stage = job.stage || ''
  let processed = job.stats?.lines_processed ?? 0
  let total = job.files ? job.files.reduce((acc, f) => acc + (f.total || 0), 0) : 0
  if (current !== null) {
    stage = current.label
    processed = current.done !== null && current.total !== null ? current.done : 0
    total = current.done !== null && current.total !== null ? current.total : 0
  }

  let state: RunStatus['state']
  if (job.status === 'running' || job.status === 'queued') {
    state = 'running'
  } else if (job.status === 'paused') {
    state = job.pausing ? 'pausing' : 'paused'
  } else if (job.status === 'cancelled' && job.finished_at === null) {
    state = 'stopping'
  } else {
    state = 'idle'
  }

  const wait = batchWait(job)
  return {
    state, stage, processed, total, jobId: job.id, quota: job.quota,
    ...(wait ? { batch: wait } : {}),
  }
}

export function useRunStatus(slug: string, key?: string, pollMs = 3000): RunStatus {
  const [prevSlug, setPrevSlug] = useState(slug)
  const [status, setStatus] = useState<RunStatus>({
    state: 'unknown',
    stage: '',
    processed: 0,
    total: 0,
  })

  if (slug !== prevSlug) {
    setPrevSlug(slug)
    setStatus({ state: 'unknown', stage: '', processed: 0, total: 0 })
  }

  // Read again on a timer only while a run is live (or the last read failed): an idle project is read on a new key
  // (the rail passes the route and the project's last run, which the shell reads on every navigation and refresh)
  // and when the tab is shown again, so a run started on another device shows then. A hidden tab reads nothing.
  useEffect(() => {
    if (!slug) return

    let current = true
    let timer: ReturnType<typeof setTimeout> | null = null
    let reading = false

    async function poll() {
      timer = null
      if (document.visibilityState === 'hidden') return
      reading = true
      let next: RunStatus
      try {
        next = runStatusOf(await getLatestJob(slug))
      } catch (err) {
        next = { state: err instanceof ApiError && err.status === 404 ? 'idle' : 'unknown', stage: '', processed: 0, total: 0 }
      } finally {
        reading = false
      }
      if (!current) return
      setStatus(next)
      if (next.state !== 'idle') timer = setTimeout(poll, pollMs)
    }

    function onVisibility() {
      if (document.visibilityState !== 'visible' || reading) return
      if (timer !== null) clearTimeout(timer)
      void poll()
    }

    void poll()
    document.addEventListener('visibilitychange', onVisibility)

    return () => {
      current = false
      if (timer !== null) clearTimeout(timer)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [slug, key, pollMs])

  if (!slug) {
    return { state: 'unknown', stage: '', processed: 0, total: 0 }
  }

  return status
}
