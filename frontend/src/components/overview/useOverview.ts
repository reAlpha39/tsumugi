import { useEffect, useState } from 'react'
import { RUN_POLL_MS } from '../../context'
import { getOverview } from '../../services/api'
import type { OverviewData, OverviewRun } from '../../types'

/** Mirrors the backend: a run is live while it runs, waits or pauses, and while a cancelled run has not finished stopping. */
const isLive = (run: OverviewRun | null): boolean =>
  run !== null && (['running', 'queued', 'paused'].includes(run.status) || (run.status === 'cancelled' && run.finished_at === null))

interface Snapshot {
  slug: string
  data: OverviewData | null
  failed: boolean
}

/** The overview of a project, read on mount and on a slug change, and again every `RUN_POLL_MS` while its latest run is live. */
export function useOverview(slug: string): { data: OverviewData | null; failed: boolean } {
  const [snapshot, setSnapshot] = useState<Snapshot>({ slug, data: null, failed: false })
  const [reads, setReads] = useState(0)
  const mine = snapshot.slug === slug ? snapshot : { data: null, failed: false } // another project's data is not this one's
  const live = isLive(mine.data?.last_run ?? null)

  // ponytail: a bump cancels the read in flight, so a read slower than RUN_POLL_MS never lands during a live run; skip the tick while a read is in flight if that bites
  useEffect(() => {
    let current = true
    getOverview(slug).then(
      (data) => current && setSnapshot({ slug, data, failed: false }),
      // a failed poll keeps what is on screen; only a first load shows the error
      () => current && setSnapshot((prev) => (prev.slug === slug && prev.data ? prev : { slug, data: null, failed: true })),
    )
    return () => {
      current = false
    }
  }, [slug, reads])

  useEffect(() => {
    if (!live) return
    const timer = setInterval(() => setReads((n) => n + 1), RUN_POLL_MS)
    return () => clearInterval(timer)
  }, [live, slug])

  return { data: mine.data, failed: mine.failed }
}
