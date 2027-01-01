import { Fragment, type JSX } from 'react'
import { Link } from 'react-router'
import type { PrepareJob, ReferenceState } from '../../types'
import { SideCard, type SideRow } from '../common/SideCard'
import { formatRun } from '../logs/format'
import { runLook } from '../run/runLook'
import { failText, isLive, stepRow } from './runLine'

type Figure = readonly [label: string, value: number | undefined]

interface JobCardProps {
  slug: string
  title: string
  job: PrepareJob | null
  isLoaded: boolean
  /** The job's state and start: left out where the page's own pill already says them. */
  withStatus: boolean
  /** The figures under the runner; one that is 0 or missing has no row. */
  figures: Figure[]
}

/** Where the column is narrow the value may wrap after its comma, not inside the date or the duration. */
const wrapAtComma = (text: string) =>
  text.split(', ').map((part, i) => (
    <Fragment key={i}>
      {i > 0 && ', '}
      <span className="whitespace-nowrap">{part}</span>
    </Fragment>
  ))

function rowsOf(job: PrepareJob, withStatus: boolean, figures: Figure[]): SideRow[] {
  const live = isLive(job)
  const step = stepRow(job)
  const atBatch = job.status === 'cancelled' && job.chunks_total > 0 && step[0] === 'Batch'
  // An ended job keeps its last step, which may be the Judge's; the job's own runner says who ran it.
  const [stepRunner, ownRunner] = [job.summary.step?.runner, job.runner?.name]
  const runner = live ? (stepRunner ?? ownRunner) : (ownRunner ?? stepRunner)
  const started = withStatus ? formatRun(job) : ''
  const error = failText(job)

  const rows: SideRow[] = []
  if (started) rows.push(['Started', wrapAtComma(started)])
  if (withStatus && job.status !== 'done') rows.push(['Status', runLook(job).word])
  if (live || atBatch) rows.push(step)
  if (runner) rows.push(['Runner', runner])
  for (const [label, value] of figures) if (value) rows.push([label, value.toLocaleString('en-US')])
  if (error) rows.push(['Error', <span key="error" className="inline-block text-left">{error}</span>, 'text-crimson'])
  return rows
}

function JobCard({ slug, title, job, isLoaded, withStatus, figures }: JobCardProps): JSX.Element {
  const logs = job && !isLive(job) && (
    <Link to={`/p/${slug}/logs?run=${job.id}`} className="font-medium text-indigo hover:underline">Logs</Link>
  )
  return (
    <SideCard
      title={title}
      aside={logs}
      rows={isLoaded ? (job ? rowsOf(job, withStatus, figures) : []) : null}
      empty={job ? undefined : 'Not run yet'}
    />
  )
}

function prepareFigures(job: PrepareJob | null): Figure[] {
  const proposed = job?.summary.proposed ?? 0
  const judge = job?.summary.judge
  const asked = judge?.asked ?? 0
  return [
    [isLive(job) ? 'Proposed so far' : 'Proposed', proposed],
    ['Judged', asked === proposed ? 0 : asked],
    ['Accepted by the Judge', (judge?.accepted ?? 0) + (judge?.edited ?? 0)],
    ['Flagged by the Judge', judge?.flagged],
  ]
}

/** The last Reference run and the last term audit; `state` is null until it has loaded. */
export function RunCards({ slug, state }: { slug: string; state: ReferenceState | null }): JSX.Element {
  const job = state?.job ?? null
  const audit = state?.audit_job ?? null
  const auditLive = isLive(audit)
  const isAuditDone = audit?.status === 'done' || audit?.status === 'done_with_errors'

  return (
    <>
      <JobCard
        slug={slug}
        title={isLive(job) ? 'Reference run' : 'Last Reference run'}
        job={job}
        isLoaded={state !== null}
        // During an audit the page's pill is the audit's.
        withStatus={auditLive}
        figures={prepareFigures(job)}
      />
      <JobCard
        slug={slug}
        title={auditLive ? 'Term audit' : 'Last term audit'}
        job={audit}
        isLoaded={state !== null}
        withStatus={!auditLive}
        figures={[['Terms checked', isAuditDone ? audit.summary.audit?.checked : undefined]]}
      />
    </>
  )
}
