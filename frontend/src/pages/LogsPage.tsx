import { useState, type JSX } from 'react'
import { Link, useSearchParams } from 'react-router'
import { useAssistantFocus } from '../components/assistant/assistantContext'
import { secondaryButton } from '../components/common/buttons'
import { Card } from '../components/common/Card'
import { ListDetail } from '../components/common/ListDetail'
import { filterRuns, pickRun, type KindFilter, type RunFilter } from '../components/logs/filters'
import { RunDetail } from '../components/logs/RunDetail'
import { RunList } from '../components/logs/RunList'
import { useRunList } from '../components/logs/useRunList'

function runParam(value: string | null): number | null {
  if (value === null || !/^\d+$/.test(value)) return null
  return Number(value)
}

export function LogsPage({ slug }: { slug: string }): JSX.Element {
  const { runs, status, reload } = useRunList(slug)
  const [filter, setFilter] = useState<RunFilter>('all')
  const [kind, setKind] = useState<KindFilter>('all')
  const [params, setParams] = useSearchParams()
  const picked = runParam(params.get('run'))
  const setPicked = (id: number | null) =>
    setParams((prev) => {
      const next = new URLSearchParams(prev)
      if (id === null) next.delete('run')
      else next.set('run', String(id))
      return next
    }, { replace: true })

  const [prevSlug, setPrevSlug] = useState(slug)
  if (prevSlug !== slug) {
    setPrevSlug(slug)
    setFilter('all')
    setKind('all')
  }

  const visible = filterRuns(runs, filter, kind)
  const selectedId = pickRun(visible, picked)
  const open = picked !== null && selectedId !== null // on a phone: the picked run shows, not the list
  useAssistantFocus({ job_id: selectedId ?? undefined })

  return (
    <div className="flex h-full min-h-0 flex-col gap-3.5 p-5 max-[720px]:p-4">
      <h1 className={`whitespace-nowrap text-page font-semibold ${open ? 'max-[720px]:hidden' : ''}`}>Logs</h1>

      {status === 'loading' && runs.length === 0 ? null : status === 'failed' && runs.length === 0 ? (
        <div>
          <p role="alert" className="text-body text-crimson">
            Could not load the runs.
          </p>
          <button type="button" onClick={reload} className={`mt-2 ${secondaryButton}`}>
            Try again
          </button>
        </div>
      ) : runs.length === 0 ? (
        <Card className="flex flex-col items-start gap-2 p-6">
          <p className="text-body text-muted">No runs yet.</p>
          <Link to={`/p/${slug}/pipeline`} className="text-indigo underline">
            Go to Pipeline
          </Link>
        </Card>
      ) : (
        <ListDetail
          open={open}
          onBack={() => setPicked(null)}
          list={<RunList
            runs={runs}
            filter={filter}
            onFilter={setFilter}
            kind={kind}
            onKind={setKind}
            selectedId={selectedId}
            onSelect={setPicked}
            note={status === 'failed' ? 'Could not refresh the list.' : undefined}
          />}
          detail={selectedId !== null ? (
            <RunDetail
              slug={slug}
              runId={selectedId}
              onRefresh={reload}
            />
          ) : (
            <Card className="flex h-full items-center justify-center p-6 text-meta text-muted">
              No run selected.
            </Card>
          )}
        />
      )}
    </div>
  )
}
