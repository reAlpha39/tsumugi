import { Link } from 'react-router'
import { Card } from '../common/Card'
import { Pill } from '../common/Pill'
import { formatStarted, runPill } from '../logs/format'
import { compact, DASH, formatElapsed } from '../run/figures'
import type { OverviewReference, OverviewRun } from '../../types'
import { plural } from './format'

const LINK = 'font-medium text-indigo hover:underline'

/** "Today 10:00, 2 min 5 s"; a run that has not finished (or never started) shows no duration. */
function startedText(run: OverviewRun): string {
  const started = formatStarted(run.started_at ?? run.created_at)
  if (run.started_at === null || run.finished_at === null) return started
  return `${started}, ${formatElapsed(Date.parse(run.finished_at) - Date.parse(run.started_at))}`
}

function RunSummary({ slug, run }: { slug: string; run: OverviewRun }) {
  const pill = runPill({ status: run.status, finished_at: run.finished_at, failed_chunks: 0 })
  const tokens = run.tokens_in === null || run.tokens_out === null ? DASH : `${compact(run.tokens_in)} in, ${compact(run.tokens_out)} out`
  return (
    <div className="mt-2 flex flex-col gap-1 text-body">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium">{`Run ${run.id}`}</span>
        <Pill tone={pill.tone}>{pill.label}</Pill>
      </div>
      <span className="text-muted">{startedText(run)}</span>
      <span>{`${run.lines} ${run.lines === 1 ? 'line' : 'lines'}`}</span>
      <span>{tokens}</span>
      <div className="flex gap-4">
        <Link to={`/p/${slug}/pipeline`} className={LINK}>
          Pipeline
        </Link>
        <Link to={`/p/${slug}/logs`} className={LINK}>
          Logs
        </Link>
      </div>
    </div>
  )
}

/** The latest run, and the Reference counts under it. */
export function LastRunCard({ slug, run, reference }: { slug: string; run: OverviewRun | null; reference: OverviewReference }) {
  const named = reference.auto_named > 0 ? ` (${reference.auto_named} named automatically)` : ''
  return (
    <Card as="section" aria-labelledby="overview-last-run" className="px-5 py-4">
      <h3 id="overview-last-run" className="text-pane font-semibold">
        Last run
      </h3>
      {run ? <RunSummary slug={slug} run={run} /> : <p className="mt-2 text-body text-muted">No runs yet.</p>}
      <h4 className="mt-4 text-body font-semibold">Reference</h4>
      <div className="mt-1 flex flex-col gap-1 text-body">
        <span>{`${plural(reference.characters, 'character', 'characters')}${named}`}</span>
        <span>{plural(reference.glossary, 'glossary entry', 'glossary entries')}</span>
        <span>{reference.style_guide_chars > 0 ? `Style guide set (${plural(reference.style_guide_chars, 'character', 'characters')})` : 'No style guide'}</span>
        <Link to={`/p/${slug}/reference`} className={`${LINK} self-start`}>
          Reference
        </Link>
      </div>
    </Card>
  )
}
