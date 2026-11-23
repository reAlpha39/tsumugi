import { Monitor, Moon, Sun, type LucideIcon } from 'lucide-react'
import { useEffect, useState, type JSX } from 'react'
import { applyTheme, getThemeChoice, watchSystemTheme, type ThemeChoice } from '../../theme'

const CHOICES: { choice: ThemeChoice; label: string; Icon: LucideIcon }[] = [
  { choice: 'light', label: 'Light', Icon: Sun },
  { choice: 'dark', label: 'Dark', Icon: Moon },
  { choice: 'system', label: 'System', Icon: Monitor },
]

export function ThemeSwitch(): JSX.Element {
  const [choice, setChoice] = useState<ThemeChoice>(getThemeChoice)

  useEffect(() => {
    if (choice !== 'system') return
    return watchSystemTheme(() => applyTheme('system'))
  }, [choice])

  function handleSelect(next: ThemeChoice) {
    applyTheme(next)
    setChoice(next)
  }

  const index = CHOICES.findIndex((c) => c.choice === choice)
  const current = CHOICES[index]
  const next = CHOICES[(index + 1) % CHOICES.length]
  const cycleLabel = `Theme: ${current.label}. Switch to ${next.label}`

  return (
    <>
      <button type="button" aria-label={cycleLabel} title={cycleLabel} onClick={() => handleSelect(next.choice)} className="flex h-8 items-center justify-center rounded-control text-muted hover:bg-paper wide:hidden">
        <current.Icon size={16} aria-hidden="true" />
      </button>
      <div
        role="group"
        aria-label="Theme"
        className="hidden wide:flex items-center justify-between gap-2 text-meta"
      >
        <span className="text-muted select-none">Theme</span>
        <div className="inline-flex rounded-control border border-rule bg-paper p-0.5">
          {CHOICES.map(({ choice: value, label, Icon }) => (
            <button
              key={value}
              type="button"
              aria-label={label}
              title={label}
              aria-pressed={choice === value}
              onClick={() => handleSelect(value)}
              className={`flex items-center rounded px-1.5 py-1 transition-colors ${
                choice === value ? 'bg-surface text-ink' : 'text-muted hover:text-ink'
              }`}
            >
              <Icon size={14} aria-hidden="true" />
            </button>
          ))}
        </div>
      </div>
    </>
  )
}
