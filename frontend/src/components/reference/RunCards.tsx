import { Fragment, type JSX, type ReactNode } from 'react'
import { Link } from 'react-router'
import type { AuditJob, PrepareJob, ReferenceState } from '../../types'
import { formatRun } from '../logs/format'
import { runLook } from '../run/runLook'
import { StatePill } from '../run/RunState'
import { HomeCard, Rows } from './HomeCard'
import { failText, isLive, stepRow } from './runLine'

interface JobCardProps {
  slug: string
  job: PrepareJob | null
  /** The job's state and start: left out where the page's own pill already says them. */
  withStatus: boolean
  /** The figure under the runner, when the job has one. */
  figure: (live: boolean) => [label: string, value: number | undefined]
}

/** Where the column is narrow the value may wrap after its comma, not inside the date or the duration. */
const wrapAtComma = (text: string) =>
  text.split(', ').map((part, i) => (
    <Fragment key={i}>
      {i > 0 && ', '}
      <span className="whitespace-nowrap">{part}</span>
    </Fragment>
  ))

function rowsOf({ job, withStatus, figure }: JobCardProps & { job: PrepareJob }, live: boolean): [string, ReactNode][] {
  const step = stepRow(job)
  const atBatch = job.status === 'cancelled' && job.chunks_total > 0 && step[0] === 'Batch'
  // An ended job keeps its last step, which may be the Judge's; the job's own runner says who ran it.
  const [stepRunner, ownRunner] = [job.summary.step?.runner, job.runner?.name]
  const runner = live ? (stepRunner ?? ownRunner) : (ownRunner ?? stepRunner)
  const [label, value] = figure(live)
  const started = withStatus ? formatRun(job) : ''
  return [
    ...(started ? [['Started', wrapAtComma(started)] as [string, ReactNode]] : []),
    ...(live || atBatch ? [step] : []),
    ...(runner ? [['Runner', runner] as [string, string]] : []),
    ...(value !== undefined ? [[label, value.toLocaleString('en-US')] as [string, string]] : []),
  ]
}

function JobBody(props: JobCardProps & { job: PrepareJob }): JSX.Element {
  const { slug, job, withStatus } = props
  const live = isLive(job)
  const failed = failText(job)
  const percent = job.chunks_total > 0 ? Math.min(100, (job.chunks_done / job.chunks_total) * 100) : 0
  return (
    <>
      {withStatus && <p><StatePill look={runLook(job)} /></p>}
      {live && (
        <div role="progressbar" aria-label="Run progress" aria-valuemin={0} aria-valuemax={job.chunks_total} aria-valuenow={job.chunks_done} className="h-1.5 overflow-hidden rounded-full bg-rule">
          <div className="h-full rounded-full bg-indigo-solid" style={{ width: `${percent}%` }} />
        </div>
      )}
      <Rows rows={rowsOf(props, live)} />
      {failed && <p className="wrap-anywhere text-crimson">{failed}</p>}
      {!live && <Link to={`/p/${slug}/logs?run=${job.id}`} className="self-start font-medium text-indigo hover:underline">Logs</Link>}
    </>
  )
}

/** The last Reference run and the last term audit; `state` is null until it has loaded. */
export function RunCards({ slug, state }: { slug: string; state: ReferenceState | null }): JSX.Element {
  const job = state?.job ?? null
  const audit: AuditJob | null = state?.audit_job ?? null
  const auditLive = isLive(audit)
  const jobCard = (props: Omit<JobCardProps, 'slug'>) =>
    state && (props.job ? <JobBody slug={slug} {...props} job={props.job} /> : <p className="text-muted">Not run yet</p>)

  return (
    <>
      <HomeCard title={isLive(job) ? 'Reference run' : 'Last Reference run'}>
        {jobCard({
          job,
          // During an audit the page's pill is the audit's.
          withStatus: auditLive,
          figure: (live) => [live ? 'Proposed so far' : 'Proposed', job?.summary.proposed],
        })}
      </HomeCard>
      <HomeCard title={auditLive ? 'Term audit' : 'Last term audit'}>
        {jobCard({ job: audit, withStatus: !auditLive, figure: () => ['Terms checked', audit?.status === 'done' || audit?.status === 'done_with_errors' ? audit.summary.audit?.checked : undefined] })}
      </HomeCard>
    </>
  )
}
