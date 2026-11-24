import { useEffect, useRef, type JSX } from 'react'
import { Card } from '../common/Card'
import { ScrollRegion } from '../common/ScrollRegion'
import type { JobFile, JobOut } from '../../types'

export const FILES_LEAD_PX = 80

function fileState(file: JobFile): 'done' | 'running' | 'waiting' {
  if (file.processed >= file.total) return 'done'
  if (file.processed > 0) return 'running'
  return 'waiting'
}

function progressPercent(file: JobFile, state: 'done' | 'running' | 'waiting'): number {
  if (state === 'done') return 100
  if (state === 'waiting' || file.total <= 0) return 0
  return Math.min(100, Math.floor((file.processed / file.total) * 100))
}

export function RunFiles({ job }: { job: JobOut | null }): JSX.Element {
  const files = job?.files ?? []
  const doneCount = files.filter((f) => f.processed >= f.total).length
  const listRef = useRef<HTMLDivElement>(null)
  const placedJobIdRef = useRef<number | null>(null)

  useEffect(() => {
    if (!job || !job.files.length) return
    if (placedJobIdRef.current === job.id) return
    placedJobIdRef.current = job.id
    const row = listRef.current?.querySelector<HTMLElement>('li:not([data-state="done"])')
    if (row && listRef.current) {
      listRef.current.scrollTop = Math.max(0, row.offsetTop - FILES_LEAD_PX)
    }
  }, [job])

  return (
    <Card as="section" aria-labelledby="run-files" className="flex min-h-0 flex-1 flex-col max-[720px]:flex-none">
      <div className="flex shrink-0 items-center justify-between border-b border-rule px-4 py-3">
        <h2 id="run-files" className="font-semibold text-pane">
          Files
        </h2>
        {files.length > 0 && (
          <span className="text-meta text-muted">
            {doneCount} of {files.length} done
          </span>
        )}
      </div>
      <ScrollRegion label="File list" innerRef={listRef} className="relative px-4 pt-1 max-[720px]:overflow-visible">
        {files.length === 0 ? (
          <p className="py-2 text-muted">No files yet.</p>
        ) : (
          <ul className="flex flex-col gap-3 py-2">
            {files.map((file) => {
              const state = fileState(file)
              const pct = progressPercent(file, state)
              const countClass =
                state === 'done'
                  ? 'text-moss'
                  : state === 'running'
                    ? 'font-medium text-indigo'
                    : 'text-muted'
              const fillClass =
                state === 'done'
                  ? 'bg-moss'
                  : state === 'running'
                    ? 'bg-indigo-solid'
                    : ''

              return (
                <li key={file.path} data-state={state} className="flex flex-col gap-1.5 py-1.5">
                  <div className="flex items-center justify-between gap-2 text-sm">
                    <span className="truncate" title={file.path}>
                      {file.path}
                    </span>
                    <span className={`shrink-0 ${countClass}`}>
                      {file.processed} of {file.total}
                    </span>
                  </div>
                  <div
                    role="progressbar"
                    aria-label={file.path}
                    aria-valuemin={0}
                    aria-valuenow={file.processed}
                    aria-valuemax={file.total}
                    className="h-1.5 rounded-full bg-paper"
                  >
                    <div
                      className={`h-full rounded-full ${fillClass}`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </ScrollRegion>
    </Card>
  )
}
