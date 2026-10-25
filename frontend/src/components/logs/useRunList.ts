import { useCallback, useEffect, useRef, useState } from 'react'
import { listJobs } from '../../services/api'
import type { RunListItem } from '../../types'

export const RUNS_PAGE = 500

export type ReadStatus = 'loading' | 'ready' | 'failed'

export interface RunListState {
  runs: RunListItem[]
  status: ReadStatus
  reload: () => void
}

interface ListSnapshot {
  slug: string
  runs: RunListItem[]
  status: ReadStatus
}

// ponytail: loads every run, 500 per request; the rows are small (no log), so a project with thousands of runs would want paging in the UI.
async function fetchAllRuns(slug: string, isCurrent: () => boolean): Promise<RunListItem[]> {
  let runs: RunListItem[] = []
  for (;;) {
    const page = await listJobs(slug, { limit: RUNS_PAGE, offset: runs.length })
    if (!isCurrent()) return runs
    runs = [...runs, ...page.items]
    if (page.items.length === 0 || runs.length >= page.total) {
      return runs
    }
  }
}

export function useRunList(slug: string): RunListState {
  const [snapshot, setSnapshot] = useState<ListSnapshot>({
    slug,
    runs: [],
    status: 'loading',
  })
  const [reads, setReads] = useState(0)
  const seqRef = useRef(0)

  useEffect(() => {
    let current = true
    const seq = ++seqRef.current

    fetchAllRuns(slug, () => current && seq === seqRef.current).then(
      (runs) => {
        if (!current || seq !== seqRef.current) return
        setSnapshot({ slug, runs, status: 'ready' })
      },
      () => {
        if (!current || seq !== seqRef.current) return
        setSnapshot((prev) => ({
          slug,
          runs: prev.slug === slug ? prev.runs : [],
          status: 'failed',
        }))
      },
    )

    return () => {
      current = false
    }
  }, [slug, reads])

  const reload = useCallback(() => {
    setReads((n) => n + 1)
  }, [])

  const isCurrent = snapshot.slug === slug

  return {
    runs: isCurrent ? snapshot.runs : [],
    status: isCurrent ? snapshot.status : 'loading',
    reload,
  }
}
