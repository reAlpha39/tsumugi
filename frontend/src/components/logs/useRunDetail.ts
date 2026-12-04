import { useCallback, useEffect, useRef, useState } from 'react'
import { getJob } from '../../services/api'
import { fullLog } from '../run/useRunStream'
import type { EventOut, JobOut } from '../../types'
import type { ReadStatus } from './useRunList'

export interface RunDetailState {
  job: JobOut | null
  events: EventOut[]
  status: ReadStatus
  refreshing: boolean
  /** The job and events are the previous run's, kept on screen until the asked-for run arrives. */
  stale: boolean
  refresh: () => void
}

interface DetailSnapshot {
  slug: string
  id: number
  job: JobOut | null
  events: EventOut[]
  status: ReadStatus
}

export function useRunDetail(slug: string, id: number): RunDetailState {
  const [snapshot, setSnapshot] = useState<DetailSnapshot>({
    slug,
    id,
    job: null,
    events: [],
    status: 'loading',
  })
  const [refreshing, setRefreshing] = useState(false)
  const [reads, setReads] = useState(0)
  const seqRef = useRef(0)

  useEffect(() => {
    let current = true
    const seq = ++seqRef.current

    // The effect only sets state in promise callbacks; refresh sets state from the click handler (the repo's lint rule forbids a synchronous setState in an effect).
    Promise.all([getJob(slug, id), fullLog(slug, id)]).then(
      ([job, events]) => {
        if (!current || seq !== seqRef.current) return
        setSnapshot({ slug, id, job, events, status: 'ready' })
        setRefreshing(false)
      },
      () => {
        if (!current || seq !== seqRef.current) return
        setSnapshot((prev) => ({
          slug,
          id,
          job: prev.slug === slug && prev.id === id ? prev.job : null,
          events: prev.slug === slug && prev.id === id ? prev.events : [],
          status: 'failed',
        }))
        setRefreshing(false)
      },
    )

    return () => {
      current = false
    }
  }, [slug, id, reads])

  const refresh = useCallback(() => {
    setRefreshing(true)
    setReads((n) => n + 1)
  }, [])

  const isCurrent = snapshot.slug === slug && snapshot.id === id

  return {
    job: snapshot.job,
    events: snapshot.events,
    status: isCurrent ? snapshot.status : 'loading',
    refreshing: isCurrent ? refreshing : false,
    stale: !isCurrent,
    refresh,
  }
}
