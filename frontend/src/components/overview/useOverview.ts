import { useEffect, useRef, useState } from 'react'
import { RUN_POLL_MS } from '../../context'
import { getOverview } from '../../services/api'
import type { OverviewData, OverviewRun } from '../../types'
import { useAssistantChanges } from '../assistant/assistantContext'

/** Mirrors the backend: a run is live while it runs, waits or pauses, and while a cancelled run has not finished stopping. */
const isLive = (run: OverviewRun | null): boolean =>
  run !== null && (['running', 'queued', 'paused'].includes(run.status) || (run.status === 'cancelled' && run.finished_at === null))

interface Snapshot {
  slug: string
  data: OverviewData | null
  failed: boolean
}

/** The overview of a project, read on mount, on a slug change and on an assistant change, and again every `RUN_POLL_MS` while its latest run is live. */
export function useOverview(slug: string): { data: OverviewData | null; failed: boolean } {
  const [snapshot, setSnapshot] = useState<Snapshot>({ slug, data: null, failed: false })
  const mine = snapshot.slug === slug ? snapshot : { data: null, failed: false } // another project's data is not this one's
  // A change starts the effect again, which drops a read that is out: its answer can be older than the change.
  const [changes, setChanges] = useState(0)
  useAssistantChanges(() => setChanges((n) => n + 1))
  // The project whose last read found a live run. Kept outside the effect, so a failed read after a change polls on.
  const liveSlug = useRef<string | null>(null)

  useEffect(() => {
    let current = true
    let isReading = false
    const read = () => {
      isReading = true
      getOverview(slug).then(
        (data) => {
          if (!current) return
          isReading = false
          liveSlug.current = isLive(data.last_run) ? slug : null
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
      if (liveSlug.current === slug && !isReading) read()
    }, RUN_POLL_MS)
    return () => {
      current = false
      clearInterval(timer)
    }
  }, [slug, changes])

  return { data: mine.data, failed: mine.failed }
}
