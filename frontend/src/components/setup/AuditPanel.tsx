import { LoaderCircle } from 'lucide-react'
import { useCallback, useEffect, useRef, useState, type JSX } from 'react'
import {
  acceptProposal, ApiError, getAudit, rejectProposal, restoreProposal, rollbackProposal, stopJob,
} from '../../services/api'
import type { AuditJob, AuditOut, AuditProposal, ProposalEdit } from '../../types'
import { BusyButton } from '../common/BusyButton'
import { dangerButton, secondaryButton } from '../common/buttons'
import { scanJudgeCounts } from '../common/judgeCounts'
import { formatStarted } from '../logs/format'
import { AuditCard } from './AuditCard'

const POLL_MS = 2000
const WRAP = 'break-words [overflow-wrap:anywhere]'

interface AuditPanelProps {
  slug: string
  /** Bumped by the page after it starts an audit, so the panel reads the new job at once. */
  refreshKey: number
  /** The waiting count, for the tab badge. */
  onWaitingCount?: (count: number) => void
  /** The latest audit job, so the header can disable Scan and Audit terms while it runs. */
  onJobChange?: (job: AuditJob | null) => void
}

const isRunning = (job: AuditJob | null | undefined) => job?.status === 'queued' || job?.status === 'running'
const isWaiting = (item: AuditProposal) => item.status === 'pending' || item.status === 'flagged'

function JobLine({ job, busy, onStop }: { job: AuditJob; busy: boolean; onStop: () => void }): JSX.Element | null {
  if (isRunning(job)) {
    return (
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-3">
          <LoaderCircle data-testid="audit-spinner" className="size-4 shrink-0 animate-spin text-indigo" aria-hidden />
          <p className="text-body font-medium">Auditing terms</p>
          <p className="text-meta text-muted">{job.chunks_total === 0 ? 'Starting' : `Batch ${job.chunks_done} of ${job.chunks_total}`}</p>
          <BusyButton className={dangerButton} disabled={busy} onClick={onStop}>Stop</BusyButton>
        </div>
        {job.chunks_total > 0 && (
          <div
            role="progressbar"
            aria-label="Audit progress"
            aria-valuemin={0}
            aria-valuemax={job.chunks_total}
            aria-valuenow={job.chunks_done}
            className="h-1.5 w-full overflow-hidden rounded-full bg-rule"
          >
            <div
              className="h-full rounded-full bg-indigo-solid transition-all"
              style={{ width: `${Math.min(100, (100 * job.chunks_done) / job.chunks_total)}%` }}
            />
          </div>
        )}
      </div>
    )
  }
  const audit = job.summary.audit
  const judge = scanJudgeCounts(job.summary)
  return (
    <div className={`flex flex-col gap-1 text-body ${WRAP}`}>
      {audit && (
        <p>
          Last audit {formatStarted(job.finished_at ?? job.started_at ?? '')}: {audit.checked} terms checked, {audit.accepted} accepted automatically, {audit.judged} settled by the Judge, {audit.declined} declined, {audit.waiting} left for you, {audit.sent_back} lines sent back
        </p>
      )}
      {judge && <p className="text-meta text-muted">{judge}</p>}
      {job.error && (job.status === 'failed' || job.status === 'cancelled') && <p>The last audit stopped: {job.error}</p>}
    </div>
  )
}

export function AuditPanel({ slug, refreshKey, onWaitingCount, onJobChange }: AuditPanelProps): JSX.Element {
  const [data, setData] = useState<AuditOut | null>(null)
  const [loadFailed, setLoadFailed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const seq = useRef(0)
  // The page's callbacks change identity every render; reading them through refs keeps load stable.
  const callbacks = useRef({ onWaitingCount, onJobChange })
  useEffect(() => {
    callbacks.current = { onWaitingCount, onJobChange }
  })

  /** Reads the audit; null when the read failed or a newer read superseded it. */
  const load = useCallback(async (): Promise<AuditOut | null> => {
    const mine = ++seq.current
    try {
      const next = await getAudit(slug)
      if (mine !== seq.current) return null
      setData(next)
      setLoadFailed(false)
      callbacks.current.onWaitingCount?.(next.counts.waiting)
      callbacks.current.onJobChange?.(next.job)
      return next
    } catch {
      if (mine === seq.current) setLoadFailed(true)
      return null
    }
  }, [slug])

  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect -- reads the audit of the new slug; the state is set after the fetch
    void load()
    return () => { seq.current += 1 }
  }, [load, refreshKey])

  const running = isRunning(data?.job)
  useEffect(() => {
    if (!running) return
    let timer: ReturnType<typeof setTimeout> | null = null
    let cancelled = false
    const poll = async () => {
      const next = await load()
      if (cancelled) return
      // A dropped reply says nothing about the job, so keep polling.
      if (!next || isRunning(next.job)) timer = setTimeout(poll, POLL_MS)
    }
    timer = setTimeout(poll, POLL_MS)
    return () => {
      cancelled = true
      if (timer) clearTimeout(timer)
    }
  }, [load, running])

  // One write at a time, then reload. A 404 or 409 means it was settled elsewhere: reload and show why.
  const act = async (call: () => Promise<unknown>, fallback: string) => {
    if (busy) return
    setBusy(true)
    setError(null)
    try {
      await call()
    } catch (err) {
      const settledElsewhere = err instanceof ApiError && (err.status === 404 || err.status === 409)
      if (settledElsewhere) await load()
      // A 404 says only that it is already gone, and the reload shows that.
      if (!(err instanceof ApiError && err.status === 404)) setError(err instanceof ApiError && err.detail ? err.detail : fallback)
      setBusy(false)
      return
    }
    await load()
    setBusy(false)
  }

  const accept = (id: number, edit: ProposalEdit) => act(() => acceptProposal(slug, id, edit), 'Could not accept proposal.')
  const reject = (id: number) => act(() => rejectProposal(slug, id), 'Could not reject proposal.')
  const restore = (id: number) => act(() => restoreProposal(slug, id), 'Could not restore proposal.')
  const rollback = (id: number) => act(() => rollbackProposal(slug, id), 'Could not roll back proposal.')
  const stop = () => data?.job ? act(() => stopJob(slug, data.job!.id), 'Could not stop the audit.') : undefined

  if (!data && !loadFailed) return <p className="text-body text-muted">Loading the term audit…</p>

  const card = (item: AuditProposal) => (
    <AuditCard key={item.id} slug={slug} item={item} busy={busy} onAccept={accept} onReject={reject} onRestore={restore} onRollback={rollback} />
  )
  const items = data?.items ?? []
  const waiting = items.filter(isWaiting)
  const collapsed: [string, AuditProposal[]][] = [
    ['Accepted', items.filter((i) => i.status === 'accepted')],
    ['Declined', items.filter((i) => i.status === 'declined')],
    ['Rejected', items.filter((i) => i.status === 'rejected')],
  ]

  return (
    <section aria-label="Term audit" className="flex min-h-0 min-w-0 flex-col gap-3 overflow-y-auto">
      {loadFailed && (
        <div className="flex flex-wrap items-center gap-3">
          <p role="alert" className="text-body text-crimson">Could not load the term audit.</p>
          <BusyButton className={secondaryButton} onClick={() => { void load() }}>Retry</BusyButton>
        </div>
      )}
      {error && <p role="alert" className={`text-body text-crimson ${WRAP}`}>{error}</p>}
      {data?.job && <JobLine job={data.job} busy={busy} onStop={stop} />}
      {data && items.length === 0 && !data.job && (
        <p className="text-body text-muted">No audit yet. Audit terms reads the translated lines and proposes glossary entries for names rendered more than one way.</p>
      )}
      {data && waiting.length === 0 && (items.length > 0 || data.job) && <p className="text-body text-muted">Nothing waits for you.</p>}
      {waiting.map(card)}
      {collapsed.filter(([, list]) => list.length > 0).map(([label, list]) => (
        <details key={label} className="min-w-0">
          <summary className="cursor-pointer text-body text-muted">{label} ({list.length})</summary>
          <div className="mt-2 flex min-w-0 flex-col gap-3">{list.map(card)}</div>
        </details>
      ))}
    </section>
  )
}
