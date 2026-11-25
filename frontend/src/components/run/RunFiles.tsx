import { useEffect, useRef, type JSX } from 'react'
import { Card } from '../common/Card'
import { ScrollRegion } from '../common/ScrollRegion'
import type { JobFile, JobOut } from '../../types'

export const FILES_LEAD_PX = 80

// 'none': the file has no line in the stage that is running, so it is neither waiting nor done
type FileState = 'done' | 'running' | 'waiting' | 'none'

function fileState(file: JobFile): FileState {
  if (file.total === 0) return 'none'
  if (file.processed >= file.total) return 'done'
  if (file.processed > 0) return 'running'
  return 'waiting'
}

function progressPercent(file: JobFile, state: FileState): number {
  if (state === 'done') return 100
  if (state !== 'running') return 0
  return Math.min(100, Math.floor((file.processed / file.total) * 100))
}

export function RunFiles({ job }: { job: JobOut | null }): JSX.Element {
  const files = job?.files ?? []
  const counted = files.filter((f) => fileState(f) !== 'none')
  const doneCount = counted.filter((f) => fileState(f) === 'done').length
  // While a run is on, each file counts its lines through the stage running now (the server resets them per stage)
  const stage = job?.stages.find((s) => s.state === 'current')
  const listRef = useRef<HTMLDivElement>(null)
  const placedRef = useRef<string | null>(null)

  // Placed once per run and stage, so a progress update keeps where the owner scrolled
  const placement = job ? `${job.id}:${stage?.key ?? ''}` : null
  useEffect(() => {
    if (!job || !job.files.length) return
    if (placedRef.current === placement) return
    placedRef.current = placement
    const row = listRef.current?.querySelector<HTMLElement>('li[data-state="running"], li[data-state="waiting"]')
    if (row && listRef.current) {
      listRef.current.scrollTop = Math.max(0, row.offsetTop - FILES_LEAD_PX)
    }
  }, [job, placement])

  return (
    <Card as="section" aria-labelledby="run-files" className="flex min-h-0 flex-1 flex-col max-[720px]:flex-none">
      <div className="flex shrink-0 items-center justify-between border-b border-rule px-4 py-3">
        <h2 id="run-files" className="font-semibold text-pane">
          Files
        </h2>
        {files.length > 0 && (
          <span className="text-meta text-muted">
            {stage ? `${stage.label}: ` : ''}
            {doneCount} of {counted.length} done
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
                      {file.total === 0 ? 'Nothing to do' : `${file.processed} of ${file.total}`}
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
