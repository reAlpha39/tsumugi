import { useEffect, useMemo, useRef, useState, type JSX } from 'react'
import { Link } from 'react-router'
import { secondaryButton } from '../common/buttons'
import { Card } from '../common/Card'
import { TokenFigures } from '../common/TokenFigures'
import { copyText } from '../common/copyText'
import { ScrollRegion } from '../common/ScrollRegion'
import { EventList } from '../run/EventList'
import { FailureCard } from './FailureCard'
import { buildFailures } from './failures'
import {
  formatStarted,
  isTrimmed,
  linesOf,
  replyText,
  startedOf,
  costText,
  type LogsView,
} from './format'
import { logText } from './logText'
import { resultCells, unreadableOf } from './resultCells'
import { useRunDetail } from './useRunDetail'

export const COPY_STATUS_MS = 3000

export interface RunDetailProps {
  slug: string
  runId: number
  onRefresh?: () => void
}

export function RunDetail({ slug, runId, onRefresh }: RunDetailProps): JSX.Element {
  const { job, events, status, refreshing, stale, refresh } = useRunDetail(slug, runId)

  const [picked, setPicked] = useState<LogsView | null>(null)
  const [copyStatus, setCopyStatus] = useState<string | null>(null)
  // Per-run choices reset when the next run arrives, not when it is clicked, so the run on screen keeps its own.
  const shownRunId = job?.id ?? null
  const [prevShownId, setPrevShownId] = useState(shownRunId)
  if (prevShownId !== shownRunId) {
    setPrevShownId(shownRunId)
    setPicked(null)
    setCopyStatus(null)
  }
  const entriesRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (entriesRef.current) entriesRef.current.scrollTop = 0
  }, [shownRunId])
  const copyTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    return () => {
      if (copyTimerRef.current !== null) {
        clearTimeout(copyTimerRef.current)
      }
    }
  }, [])

  // Name speakers and Extract log their result as plain steps, so a clean run of theirs opens on Verbose.
  const quiet = job?.kind === 'names' || job?.kind === 'extract'
  const batched = job?.kind === 'prepare' || job?.kind === 'audit' || job?.kind === 'names'
  const view: LogsView = picked ?? (job && job.log.length > 0 ? 'failures' : quiet ? 'verbose' : 'decisions')

  const failures = useMemo(() => (job ? buildFailures(job.log, events) : []), [job, events])

  const handleViewChange = (nextView: LogsView) => {
    setPicked(nextView)
    if (copyTimerRef.current !== null) {
      clearTimeout(copyTimerRef.current)
      copyTimerRef.current = null
    }
    setCopyStatus(null)
  }

  const handleRefresh = () => {
    refresh()
    onRefresh?.()
  }

  const handleCopy = async () => {
    if (!job) return
    if (copyTimerRef.current !== null) {
      clearTimeout(copyTimerRef.current)
      copyTimerRef.current = null
    }
    const text = logText({ job, view, events, failures })
    const success = await copyText(text)
    if (success) {
      setCopyStatus('Copied')
    } else {
      setCopyStatus('Could not copy the log.')
    }
    copyTimerRef.current = setTimeout(() => {
      setCopyStatus(null)
      copyTimerRef.current = null
    }, COPY_STATUS_MS)
  }

  if (job === null) {
    if (status === 'failed') {
      return (
        <Card as="section" aria-label="Run detail" className="@container flex min-h-0 flex-col overflow-hidden">
          <div className="space-y-3 p-4">
            <p role="alert" className="text-crimson">
              Could not load this run.
            </p>
            <button type="button" onClick={handleRefresh} className={secondaryButton}>
              Try again
            </button>
          </div>
        </Card>
      )
    }

    return (
      <Card as="section" aria-label="Run detail" className="@container flex min-h-0 flex-col overflow-hidden">
        <p className="p-4 text-meta text-muted">Loading the run.</p>
      </Card>
    )
  }

  let countText = ''
  if (view === 'failures') {
    const failed = failures.filter((f) => f.kind !== 'recovered').length
    const recovered = failures.filter((f) => f.kind === 'recovered').length
    countText =
      job.chunks_total > 0
        ? `${failed} of ${job.chunks_total} ${job.kind === 'prepare' || job.kind === 'audit' ? 'batches' : 'chunks'} failed`
        : `${failed} failed`
    if (recovered > 0) {
      countText += `, ${recovered} recovered`
    }
  } else if (view === 'decisions') {
    const n = events.filter((e) => e.decision).length
    countText = `${n} ${n === 1 ? 'event' : 'events'}`
  } else {
    const n = events.length
    countText = `${n} ${n === 1 ? 'event' : 'events'}`
  }

  const decisionEvents = events.filter((e) => e.decision)
  const pipeline = job.kind === null || job.kind === 'pipeline'
  const results = pipeline ? [] : resultCells(job.kind ?? 'pipeline', job.summary)
  const unreadable = job.kind === 'extract' ? unreadableOf(job.summary) : []

  return (
    <Card
      as="section"
      aria-label="Run detail"
      aria-busy={stale}
      className={`@container flex min-h-0 flex-col overflow-hidden${stale ? ' opacity-60' : ''}`}
    >
      {/* Strip */}
      <dl className="grid grid-cols-[repeat(auto-fit,minmax(9rem,1fr))] border-b border-rule">
        <div className="border-r border-rule p-3">
          <dt className="text-meta text-muted">Started</dt>
          <dd className="break-normal text-pane font-semibold">{formatStarted(startedOf(job))}</dd>
        </div>
        <div className="border-r border-rule p-3">
          <dt className="text-meta text-muted">Runner</dt>
          <dd className="break-normal text-pane font-semibold">{job.runner.name ?? 'n/a'}</dd>
        </div>
        {pipeline ? (
          <>
            <div className="border-r border-rule p-3">
              <dt className="text-meta text-muted">Lines</dt>
              <dd className="break-normal text-pane font-semibold">{linesOf(job).toLocaleString('en-US')}</dd>
            </div>
            <div className="border-r border-rule p-3">
              <dt className="text-meta text-muted">Failed chunks</dt>
              <dd className={`break-normal text-pane font-semibold ${job.log.length > 0 ? 'text-crimson' : ''}`}>
                {job.log.length}
              </dd>
            </div>
          </>
        ) : (
          results.map((cell) => (
            <div key={cell.label} className="border-r border-rule p-3">
              <dt className="text-meta text-muted">{cell.label}</dt>
              <dd className={`break-normal text-pane font-semibold ${cell.tone === 'crimson' ? 'text-crimson' : ''}`}>
                {cell.value}
              </dd>
            </div>
          ))
        )}
        <div className="border-r border-rule p-3">
          <dt className="text-meta text-muted">Average reply</dt>
          <dd className="break-normal text-pane font-semibold">
            {replyText(job.stats.avg_latency_ms)}
          </dd>
        </div>
        <div className="border-r border-rule p-3">
          <dt className="text-meta text-muted">Tokens</dt>
          <dd className="break-normal text-pane font-semibold"><TokenFigures stats={job.stats} empty="n/a" /></dd>
        </div>
        <div className="p-3">
          <dt className="text-meta text-muted">Cost</dt>
          <dd className="break-normal text-pane font-semibold">{costText(job.stats)}</dd>
        </div>
      </dl>
      {unreadable.length > 0 && (
        <div className="border-b border-rule px-4 py-3">
          <p className="text-meta text-muted">Could not read</p>
          <ul className="mt-1 text-body">
            {unreadable.map((name) => (
              <li key={name} className="break-all">{name}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Bar */}
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-rule px-4 py-3">
        <div
          role="group"
          aria-label="View"
          className="inline-flex rounded-control border border-rule bg-paper p-0.5 text-meta"
        >
          <button
            type="button"
            aria-pressed={view === 'decisions'}
            className={`rounded px-2.5 py-0.5 transition-colors ${
              view === 'decisions'
                ? 'bg-surface font-medium text-ink'
                : 'text-muted hover:text-ink'
            }`}
            onClick={() => handleViewChange('decisions')}
          >
            Decisions
          </button>
          <button
            type="button"
            aria-pressed={view === 'failures'}
            className={`rounded px-2.5 py-0.5 transition-colors ${
              view === 'failures'
                ? 'bg-surface font-medium text-ink'
                : 'text-muted hover:text-ink'
            }`}
            onClick={() => handleViewChange('failures')}
          >
            Failures
          </button>
          <button
            type="button"
            aria-pressed={view === 'verbose'}
            className={`rounded px-2.5 py-0.5 transition-colors ${
              view === 'verbose'
                ? 'bg-surface font-medium text-ink'
                : 'text-muted hover:text-ink'
            }`}
            onClick={() => handleViewChange('verbose')}
          >
            Verbose
          </button>
        </div>

        <div className="ml-auto flex flex-wrap items-center gap-3">
          <span className="text-meta text-muted">{countText}</span>
          <button
            type="button"
            className={secondaryButton}
            disabled={refreshing || stale}
            onClick={handleRefresh}
          >
            Refresh
          </button>
          <button
            type="button"
            className={secondaryButton}
            disabled={stale}
            onClick={handleCopy}
          >
            Copy log
          </button>
          {copyStatus && (
            <span role="status" className="text-meta text-muted">
              {copyStatus}
            </span>
          )}
        </div>
      </div>

      {status === 'failed' && (
        <div
          role="alert"
          className="border-b border-rule bg-bad-bg px-4 py-2 text-meta text-crimson"
        >
          Could not refresh the run. Showing the last snapshot.
        </div>
      )}

      {/* Entries */}
      <ScrollRegion label="Run entries" innerRef={entriesRef} className="@container flex-1 px-4 py-3">
        <div className="space-y-3">
          {job.finished_at !== null && events.length === 0 && (
            <p className="text-meta text-muted">Details of this run are no longer kept.</p>
          )}
          {job.finished_at === null && (
            <p className="text-meta text-muted">
              This run is still going, so this is a snapshot.{' '}
              <Link to={`/p/${slug}/pipeline`} className="underline hover:text-ink">
                Pipeline
              </Link>{' '}
              shows it live.
            </p>
          )}
          {view === 'verbose' && isTrimmed(job) && events.length > 0 && (
            <p className="text-meta text-muted">
              Chunk, context and reply events of this run are no longer kept. Decisions, retries and failures are.
            </p>
          )}

          {view === 'failures' && (
            failures.length === 0 ? (
              <p className="text-meta text-muted">No failures in this run.</p>
            ) : (
              <ol className="space-y-3">
                {failures.map((entry) => (
                  <FailureCard key={entry.key} entry={entry} slug={slug} batched={batched} />
                ))}
              </ol>
            )
          )}

          {view === 'decisions' && (
            decisionEvents.length > 0 ? (
              <EventList events={decisionEvents} view="decisions" slug={slug} />
            ) : events.length > 0 ? (
              <p className="text-meta text-muted">
                No decisions in this run. Switch to Verbose to see every step.
              </p>
            ) : null
          )}

          {view === 'verbose' && (
            events.length > 0 ? (
              <EventList events={events} view="verbose" slug={slug} />
            ) : job.finished_at === null ? (
              <p className="text-meta text-muted">No events yet.</p>
            ) : null
          )}
        </div>
      </ScrollRegion>
    </Card>
  )
}
