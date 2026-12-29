import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, getOrderCheck, startOrderCheck, stopOrderCheck } from '../../services/api'
import type { OrderCheck, StoryRoute } from '../../types'

const POLL_MS = 2000

/** `answers`: how many calls of the running check are done, null when none runs. `run` ends with the check's answer, or
 * with null after Stop. Leaving the page stops it: its calls would go on for minutes otherwise. */
export function useOrderCheck(slug: string) {
  const [answers, setAnswers] = useState<number | null>(null)
  const current = useRef<{ id: string | null; isStopped: boolean } | null>(null)

  const stop = useCallback(() => {
    const check = current.current
    if (!check || check.isStopped) return
    check.isStopped = true
    setAnswers(null)
    if (check.id) stopOrderCheck(slug, check.id).catch(() => undefined)
  }, [slug])

  useEffect(() => stop, [stop])

  const run = async (routes: StoryRoute[]): Promise<OrderCheck | null> => {
    const check: { id: string | null; isStopped: boolean } = { id: null, isStopped: false }
    current.current = check
    setAnswers(0)
    try {
      const { id } = await startOrderCheck(slug, routes)
      check.id = id
      if (check.isStopped) stopOrderCheck(slug, id).catch(() => undefined)
      while (!check.isStopped) {
        const state = await getOrderCheck(slug, id).catch((err: unknown) => {
          if (err instanceof ApiError && err.status === 404) throw err // the server no longer holds it
          return null // any other failure may pass
        })
        if (check.isStopped) break
        if (state?.done) return state
        if (state) setAnswers(state.answers)
        await new Promise((resolve) => setTimeout(resolve, POLL_MS))
      }
      return null
    } finally {
      if (current.current === check) {
        current.current = null
        setAnswers(null)
      }
    }
  }

  return { answers, run, stop }
}
