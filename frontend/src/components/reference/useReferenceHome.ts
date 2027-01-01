import { useEffect, useState } from 'react'
import { getReferenceHome } from '../../services/api'
import type { ReferenceHomeData, ReferenceState } from '../../types'
import { useLatestReply } from './useLatestReply'
import { jobVerdicts } from './useWaiting'

/** What was added and what is missing: the same moments without batch and step, and when a figure of "In use now" changes. */
export function useReferenceHome(slug: string, state: ReferenceState | null, changeKey: number): { data: ReferenceHomeData | null; hasFailed: boolean } {
  const figures = state && JSON.stringify([state.tabs, jobVerdicts(state.job), jobVerdicts(state.audit_job), state.in_use])
  // The first read does not wait for the state, so the first state to arrive brings nothing new.
  const [seen, setSeen] = useState({ figures, changeKey, round: 0 })
  if (seen.figures !== figures || seen.changeKey !== changeKey) {
    const isNews = seen.changeKey !== changeKey || seen.figures !== null
    setSeen({ figures, changeKey, round: seen.round + (isNews ? 1 : 0) })
  }

  const [read, setRead] = useState<{ data: ReferenceHomeData | null; hasFailed: boolean }>({ data: null, hasFailed: false })
  const [issue] = useLatestReply(slug)
  useEffect(() => {
    const apply = issue()
    getReferenceHome(slug).then(
      (data) => apply() && setRead({ data, hasFailed: false }),
      () => apply() && setRead((old) => ({ ...old, hasFailed: true })),
    )
  }, [slug, seen.round, issue])
  return read
}
