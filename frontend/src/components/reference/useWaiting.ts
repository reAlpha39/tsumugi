import { useEffect, useState } from 'react'
import type { PrepareJob, ReferenceState } from '../../types'
import type { WaitingPart } from './Decisions'
import { useLatestReply } from './useLatestReply'
import { loadWaiting, type WaitingPage, type WaitingReads, type WaitingRow } from './waitingRows'

/** A job's status and its Judge's tallies: the Judge can flag a row without changing a count. */
export const jobVerdicts = (job: PrepareJob | null) => job && [job.status, job.summary.judge, job.summary.style_judge]

/** What tells that the rows may have changed. A run's progress counts too. */
function readKey({ tabs, job, audit_job }: ReferenceState, changeKey: number): string {
  const progress = (j: PrepareJob | null) => [jobVerdicts(j), j?.chunks_done, j?.summary.step?.kind]
  return JSON.stringify([tabs, progress(job), progress(audit_job), changeKey])
}

/** The first page that asks starts the reads of all. */
function once<T>(read: () => T): () => T {
  let value: { result: T } | null = null
  return () => (value ??= { result: read() }).result
}

/** Each page has its own "newest answer", so a slow page is not dropped because a fast one answered a later round. */
function usePart(slug: string, page: WaitingPage, count: number, load: () => WaitingReads): WaitingPart {
  const [rows, setRows] = useState<WaitingRow[] | null>(null)
  const [hasFailed, setHasFailed] = useState(false)
  // A page with nothing waiting forgets its rows.
  if (count === 0 && (rows || hasFailed)) {
    setRows(null)
    setHasFailed(false)
  }
  const [issue] = useLatestReply(slug)
  useEffect(() => {
    const apply = issue()
    const read = load()[page]
    // Nothing waits, so nothing is asked, and an answer still out is too old.
    if (!read) return void apply()
    read.then(
      (next) => {
        if (!apply()) return
        setRows(next)
        setHasFailed(false)
      },
      () => apply() && setHasFailed(true),
    )
  }, [load, page, issue])
  return { page, count, rows, hasFailed }
}

/** What waits, read again when a count, a run's status, batch, step or a Judge's tally changes, and with `changeKey`. */
export function useWaiting(slug: string, state: ReferenceState | null, changeKey: number): WaitingPart[] | null {
  const key = state && readKey(state, changeKey)
  const next = () => ({ key, load: once((): WaitingReads => (state ? loadWaiting(slug, state.tabs) : {})) })
  const [round, setRound] = useState(next)
  if (round.key !== key) setRound(next())
  const parts = [
    usePart(slug, 'glossary', state?.tabs.glossary ?? 0, round.load),
    usePart(slug, 'characters', state?.tabs.characters ?? 0, round.load),
    usePart(slug, 'style-guide', state?.tabs.style_guide ?? 0, round.load),
    usePart(slug, 'audit', state?.tabs.audit ?? 0, round.load),
  ]
  return state && parts.filter(({ count }) => count > 0)
}
