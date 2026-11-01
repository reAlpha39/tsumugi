import { useEffect, useState } from 'react'
import { RUN_POLL_MS } from '../../context'
import { getOverview } from '../../services/api'
import type { OverviewData } from '../../types'

const LIVE = ['running', 'queued', 'paused']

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
  const live = LIVE.includes(mine.data?.last_run?.status ?? '')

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
