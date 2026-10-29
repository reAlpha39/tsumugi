import type { JSX } from 'react'
import type { AssistantMode } from '../../types'

const OPTIONS: { mode: AssistantMode; label: string }[] = [
  { mode: 'approval', label: 'Approval' },
  { mode: 'yolo', label: 'Yolo' },
]

/** Approval asks before an action; Yolo runs the ones that allow it. Yolo is tinted so it is not missed. */
export function ModeSwitch({ mode, onChange, disabled }: {
  mode: AssistantMode
  onChange: (mode: AssistantMode) => void
  disabled: boolean
}): JSX.Element {
  return (
    <div role="radiogroup" aria-label="Mode" className="inline-flex rounded-control border border-rule bg-paper p-0.5">
      {OPTIONS.map(({ mode: value, label }) => {
        const selected = mode === value
        const tint = value === 'yolo' ? 'bg-ochre-tint text-ochre-ink' : 'bg-surface text-ink'
        return (
          <button
            key={value}
            type="button"
            role="radio"
            aria-checked={selected}
            disabled={disabled}
            onClick={() => onChange(value)}
            className={`rounded px-2 py-0.5 text-meta transition-colors disabled:opacity-50 ${
              selected ? `${tint} font-medium` : 'text-muted hover:text-ink'
            }`}
          >
            {label}
          </button>
        )
      })}
    </div>
  )
}
