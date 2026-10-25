import type { JobFile, JobOut, Progress } from '../../types'

const DASH = '–'

function compact(n: number): string {
  if (n >= 1e6) return `${+(n / 1e6).toFixed(1)}M`
  if (n >= 1e3) return `${+(n / 1e3).toFixed(1)}k`
  return String(n)
}

function tokens(job: JobOut | null): string {
  const tin = job?.stats.tokens_in
  const tout = job?.stats.tokens_out
  return tin == null || tout == null ? DASH : `${compact(tin)} in, ${compact(tout)} out`
}

function FileRow({ file }: { file: JobFile }) {
  const complete = file.total > 0 && file.processed >= file.total
  const pct = file.total ? Math.floor((file.processed / file.total) * 100) : 0
  const word = complete ? 'done' : file.processed ? `${pct}%` : 'waiting'
  return (
    <li className="flex flex-col gap-1">
      <div className="flex justify-between gap-2">
        <span className="truncate">{file.path}</span>
        <span className="shrink-0 text-muted">{word}</span>
      </div>
      <div className="h-0.5 bg-rule">
        <div className={`h-full ${complete ? 'bg-moss' : 'bg-indigo-solid'}`} style={{ width: `${complete ? 100 : pct}%` }} />
      </div>
    </li>
  )
}

/** "This run" totals and per-file progress. */
export function RunSidebar({ job, progress }: { job: JobOut | null; progress: Progress | null }) {
  const stats = job?.stats
  const latency = stats?.avg_latency_ms
  const rows: [string, string | number | undefined][] = [
    ['Lines processed', stats?.lines_processed],
    ['Accepted so far', stats?.accepted],
    ['Need you', progress?.needs_you],
    ['Retries', stats?.retries],
    ['Tokens', tokens(job)],
    ['Average reply', latency == null ? undefined : `${(latency / 1000).toFixed(1)} s`],
  ]
  return (
    <aside className="flex w-80 shrink-0 flex-col gap-6 overflow-auto border-l border-rule px-5 py-4">
      <section aria-labelledby="this-run">
        <h2 id="this-run" className="text-pane font-semibold">
          This run
        </h2>
        <dl className="mt-2">
          {rows.map(([label, value]) => (
            <div key={label} className="flex justify-between border-b border-rule py-1.5">
              <dt className="text-muted">{label}</dt>
              <dd>{value ?? DASH}</dd>
            </div>
          ))}
        </dl>
      </section>
      <section aria-labelledby="run-files">
        <h2 id="run-files" className="text-pane font-semibold">
          Files
        </h2>
        <ul className="mt-2 flex flex-col gap-3">
          {job?.files.map((file) => <FileRow key={file.path} file={file} />)}
        </ul>
      </section>
    </aside>
  )
}
