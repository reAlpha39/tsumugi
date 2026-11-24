import type { JSX } from 'react'

export type RunView = 'log' | 'run'

const segment = (on: boolean) =>
  `inline-flex h-8 items-center justify-center rounded px-2.5 transition-colors ${on ? 'bg-surface font-medium text-ink' : 'text-muted hover:text-ink'}`

/** The phone's switch between the Live log and the This run column (Stages, This run, Files). */
export function RunViewSwitch({
  view,
  onChange,
  failed,
  className = '',
}: {
  view: RunView
  onChange: (view: RunView) => void
  failed: number
  className?: string
}): JSX.Element {
  return (
    <div
      role="group"
      aria-label="Show"
      className={`grid grid-cols-2 gap-0.5 rounded-control border border-rule bg-paper p-0.5 text-meta ${className}`}
    >
      <button type="button" aria-pressed={view === 'log'} className={segment(view === 'log')} onClick={() => onChange('log')}>
        Live log
        {failed > 0 && (
          <>
            {' '}
            <span className="ml-1.5 font-semibold text-crimson">
              {failed.toLocaleString('en-US')}{' '}
              <span className="sr-only">failed</span>
            </span>
          </>
        )}
      </button>
      <button type="button" aria-pressed={view === 'run'} className={segment(view === 'run')} onClick={() => onChange('run')}>
        This run
      </button>
    </div>
  )
}
