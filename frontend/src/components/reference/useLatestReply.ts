import { useCallback, useEffect, useRef } from 'react'

/**
 * A reload tick must not cancel the request in flight, so replies can arrive late or out of order.
 * `issue()` before a request returns `apply()`: true only if no newer reply was applied since,
 * and never after `scope` changes or unmount.
 */
export function useLatestReply(scope: string): () => () => boolean {
  const state = useRef({ issued: 0, applied: 0, epoch: 0 })
  useEffect(() => {
    const cur = state.current
    cur.epoch++
    cur.applied = 0
    return () => {
      cur.epoch++
    }
  }, [scope])
  return useCallback(() => {
    const cur = state.current
    const { epoch } = cur
    const seq = ++cur.issued
    return () => {
      if (epoch !== cur.epoch || seq < cur.applied) return false
      cur.applied = seq
      return true
    }
  }, [])
}
