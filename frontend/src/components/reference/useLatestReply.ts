import { useCallback, useEffect, useRef } from 'react'

/**
 * A reload tick must not cancel the request in flight, so replies can arrive late or out of order.
 * `issue()` before a request returns `apply()`: its sequence number (always above 0) if no newer reply
 * was applied since, else 0; always 0 after `scope` changes or unmount. `lastIssued()` is the newest number handed out.
 */
export function useLatestReply(scope: string): [issue: () => () => number, lastIssued: () => number] {
  const state = useRef({ issued: 0, applied: 0, epoch: 0 })
  useEffect(() => {
    const cur = state.current
    cur.epoch++
    cur.applied = 0
    return () => {
      cur.epoch++
    }
  }, [scope])
  const issue = useCallback(() => {
    const cur = state.current
    const { epoch } = cur
    const seq = ++cur.issued
    return () => {
      if (epoch !== cur.epoch || seq < cur.applied) return 0
      cur.applied = seq
      return seq
    }
  }, [])
  const lastIssued = useCallback(() => state.current.issued, [])
  return [issue, lastIssued]
}
