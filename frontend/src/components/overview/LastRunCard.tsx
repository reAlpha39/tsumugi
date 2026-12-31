import { Link } from 'react-router'
import { Card } from '../common/Card'
import { Pill } from '../common/Pill'
import { TokenFigures } from '../common/TokenFigures'
import { formatRun, runPill } from '../logs/format'
import { DASH } from '../run/figures'
import type { OverviewRun } from '../../types'

const LINK = 'font-medium text-indigo hover:underline'

function RunSummary({ slug, run }: { slug: string; run: OverviewRun }) {
  const pill = runPill({ ...run, failed_chunks: 0 })
  return (
    <div className="mt-2 flex flex-col gap-1 text-body">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium">{`Run ${run.id}`}</span>
        <Pill tone={pill.tone}>{pill.label}</Pill>
      </div>
      <span className="text-muted">{formatRun(run)}</span>
      <span>{`${run.lines} ${run.lines === 1 ? 'line' : 'lines'}`}</span>
      <span>
        <TokenFigures stats={run} empty={DASH} />
      </span>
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

export function LastRunCard({ slug, run }: { slug: string; run: OverviewRun | null }) {
  return (
    <Card as="section" aria-labelledby="overview-last-run" className="px-5 py-4">
      <h2 id="overview-last-run" className="text-pane font-semibold">
        Last run
      </h2>
      {run ? <RunSummary slug={slug} run={run} /> : <p className="mt-2 text-body text-muted">No runs yet.</p>}
    </Card>
  )
}
