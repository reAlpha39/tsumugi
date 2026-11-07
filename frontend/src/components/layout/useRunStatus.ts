import { useEffect, useState } from 'react'
import { ApiError, getLatestJob } from '../../services/api'
import type { JobOut, JobQuota } from '../../types'
import { batchWait, currentStage, type BatchWait } from '../run/stages'

export interface RunStatus {
  state: 'idle' | 'running' | 'paused' | 'unknown'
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
    state = 'paused'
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

  useEffect(() => {
    if (!slug) return

    let current = true
    let timer: ReturnType<typeof setTimeout> | null = null

    async function poll() {
      try {
        const job = await getLatestJob(slug)
        if (!current) return
        const next = runStatusOf(job)
        setStatus(next)
        if (next.state === 'running' || next.state === 'paused') {
          timer = setTimeout(poll, pollMs)
        }
      } catch (err) {
        if (!current) return
        if (err instanceof ApiError && err.status === 404) {
          setStatus({ state: 'idle', stage: '', processed: 0, total: 0 })
        } else {
          setStatus({ state: 'unknown', stage: '', processed: 0, total: 0 })
        }
      }
    }

    void poll()

    return () => {
      current = false
      if (timer !== null) {
        clearTimeout(timer)
      }
    }
  }, [slug, key, pollMs])

  if (!slug) {
    return { state: 'unknown', stage: '', processed: 0, total: 0 }
  }

  return status
}
