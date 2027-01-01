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
  const mine = snapshot.slug === slug ? snapshot : { data: null, failed: false } // another project's data is not this one's

  useEffect(() => {
    let current = true
    let isReading = false
    let live = false
    const read = () => {
      isReading = true
      getOverview(slug).then(
        (data) => {
          if (!current) return
          isReading = false
          live = isLive(data.last_run)
          setSnapshot({ slug, data, failed: false })
        },
        // a failed poll keeps what is on screen; only a first load shows the error
        () => {
          if (!current) return
          isReading = false
          setSnapshot((prev) => (prev.slug === slug && prev.data ? prev : { slug, data: null, failed: true }))
        },
      )
    }
    read()
    // A tick is skipped while a read is out: it is the page's heaviest query, and reads must not pile up on a slow server.
    const timer = setInterval(() => {
      if (live && !isReading) read()
    }, RUN_POLL_MS)
    return () => {
      current = false
      clearInterval(timer)
    }
  }, [slug])

  return { data: mine.data, failed: mine.failed }
}
