import type { JSX } from 'react'

export interface Chip {
  key: string
  label: string
  count: number
}

export interface FilterChipsProps {
  chips: Chip[]
  active: string
  onChange: (key: string) => void
  label: string
}

export function FilterChips({
  chips,
  active,
  onChange,
  label,
}: FilterChipsProps): JSX.Element {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-1.5">
      {chips.map((chip) => {
        const isActive = chip.key === active
        return (
          <button
            key={chip.key}
            type="button"
            aria-pressed={isActive}
            onClick={() => onChange(chip.key)}
            className={[
              'inline-flex min-h-[26px] whitespace-nowrap items-center gap-1.5 rounded-full border px-2.5 text-meta',
              isActive
                ? 'border-indigo-line bg-indigo-tint font-medium text-indigo'
                : 'border-rule text-muted hover:bg-paper',
            ].join(' ')}
          >
            <span>{chip.label}</span>
            {' '}
            <span
              className={
                isActive
                  ? 'font-semibold text-indigo'
                  : 'font-semibold text-ink'
              }
            >
              {chip.count.toLocaleString('en-US')}
            </span>
          </button>
        )
      })}
    </div>
  )
}
