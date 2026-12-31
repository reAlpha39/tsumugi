import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ApiError } from '../../services/api'
import { detailMessage } from '../common/errors'
import { MOVE_MS } from './RefList'
import { useLatestReply } from './useLatestReply'
import { showError, showSuccess } from '../common/toast'

export const ARRIVED_MS = 1400

interface Options<S> {
  slug: string
  reloadKey: number
  item: string | null // the current ?item=, to bind write errors
  load: (slug: string) => Promise<S>
  idsOf: (sources: S) => string[] // every row id, for the arrived highlight
  onChanged: () => void
}

/** A Reference tab's data: a sequence-guarded load, writes that re-read, and the arrived and leave motion. */
export function useTabData<S>({ slug, reloadKey, item, load, idsOf, onChanged }: Options<S>) {
  const [sources, setSources] = useState<S | null>(null)
  const [failed, setFailed] = useState(false)
  const [retryKey, setRetryKey] = useState(0)
  const [writing, setWriting] = useState(false)
  // A write succeeded and this tab's next load has not landed: the detail holds the item acted on, read-only.
  const [rereading, setRereading] = useState(false)
  // The message belongs to the ?item= it happened on, not to a row: a re-read may remove that row.
  const [leavingId, setLeavingId] = useState<string | null>(null)
  const settled = useRef(false) // the call succeeded: the leaving row stays collapsed until the re-read lands
  const [arrivedIds, setArrivedIds] = useState<ReadonlySet<string>>(new Set())
  const seenIds = useRef<Set<string> | null>(null) // null until the first load lands
  const timers = useRef<ReturnType<typeof setTimeout>[]>([])
  const fns = useRef({ load, idsOf })
  const itemNow = useRef(item)
  useEffect(() => {
    fns.current = { load, idsOf }
    itemNow.current = item
  })

  function markArrived(ids: string[]) {
    if (ids.length === 0) return
    setArrivedIds((prev) => new Set([...prev, ...ids]))
    timers.current.push(setTimeout(() => setArrivedIds((prev) => new Set([...prev].filter((id) => !ids.includes(id)))), ARRIVED_MS))
  }
  function endLeave() {
    if (!settled.current) return
    settled.current = false
    setLeavingId(null)
  }

  const [issueLoad, lastIssued] = useLatestReply(slug)
  const writeSeq = useRef(0) // the newest load issued when the last write succeeded: only a later one ends the re-read
  useEffect(() => {
    const apply = issueLoad()
    fns.current.load(slug).then(
      (next) => {
        const seq = apply()
        if (!seq) return
        const ids = fns.current.idsOf(next)
        const seen = seenIds.current
        seenIds.current = new Set(ids)
        markArrived(seen ? ids.filter((id) => !seen.has(id)) : [])
        setSources(next)
        setFailed(false)
        if (seq > writeSeq.current) {
          setRereading(false)
          endLeave()
        }
      },
      () => {
        const seq = apply()
        if (!seq) return
        setFailed(true)
        if (seq > writeSeq.current) {
          setRereading(false)
          endLeave()
        }
      },
    )
  }, [slug, reloadKey, retryKey, issueLoad])
  useEffect(() => () => timers.current.forEach(clearTimeout), [])
  const gone = useRef(false) // set with the commit that shows the next page, so nothing can be typed there before it
  useLayoutEffect(() => {
    gone.current = false // StrictMode mounts twice
    return () => {
      gone.current = true
    }
  }, [])

  const retry = () => setRetryKey((k) => k + 1)

  /** One write: busy, the call, a toast saying `done` (null: another write already said it), then the page and this tab re-read.
   * A 404 or 409 means someone settled it already.
   * `then` says where the write lands; an item or a page picked while the call ran wins over it. */
  async function act<T>(done: string | null, call: () => Promise<T>, then?: (result: T) => void) {
    const startItem = item
    setWriting(true)
    try {
      const result = await call()
      if (done) showSuccess(done)
      writeSeq.current = lastIssued()
      setRereading(true)
      if (!gone.current && itemNow.current === startItem) then?.(result)
      onChanged()
      retry()
    } catch (err) {
      if (err instanceof ApiError && (err.status === 404 || err.status === 409)) retry()
      if (!(err instanceof ApiError && err.status === 404)) showError(detailMessage(err, 'Could not save the change.'))
    } finally {
      setWriting(false)
    }
  }
  /** The API call and the row's leave motion run together; a refused call puts the row back at once. */
  async function leave<T>(rowId: string, call: () => Promise<T>): Promise<T> {
    setLeavingId(rowId)
    const reduced = typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
    try {
      const [result] = await Promise.all([call(), new Promise((r) => setTimeout(r, reduced ? 0 : MOVE_MS))])
      settled.current = true
      return result
    } catch (err) {
      setLeavingId(null)
      throw err
    }
  }

  return {
    sources, isLoading: !sources && !failed, failed, retry, busy: writing || rereading, rereading,
    leavingId, arrivedIds, markArrived, act, leave,
  }
}

/** The row whose detail holds unsaved text or ticks: the tab keeps it open. Leaving the ?item= it was typed on for the list gives them up; the page has asked. */
export function useTypedRow(item: string | null): { typedId: string | null; setTypedId: (id: string | null) => void } {
  const [typed, setTyped] = useState<{ id: string; item: string | null } | null>(null)
  return {
    typedId: typed && (item !== null || typed.item === null) ? typed.id : null,
    setTypedId: (id) => setTyped(id === null ? null : { id, item }),
  }
}

/** While `hold` (a re-read is out, or the detail holds unsaved text), an item that no longer resolves keeps the row shown before, not a fallback. */
export function useHeldRow<R>(linked: R | null, fallback: R | null, hold: boolean): R | null {
  const [held, setHeld] = useState<R | null>(null)
  const shown = hold ? (linked ?? held) : (linked ?? fallback)
  if (!hold && held !== shown) setHeld(shown)
  return shown
}
