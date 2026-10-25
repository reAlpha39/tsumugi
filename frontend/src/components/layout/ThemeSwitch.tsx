import { useState, type JSX } from 'react'
import { applyTheme, getInitialTheme, type Theme } from '../../theme'

export function ThemeSwitch(): JSX.Element {
  const [theme, setTheme] = useState<Theme>(() => {
    if (typeof document !== 'undefined') {
      const current = document.documentElement.dataset.theme
      if (current === 'light' || current === 'dark') {
        return current
      }
    }
    return getInitialTheme()
  })

  function handleSelect(next: Theme) {
    applyTheme(next)
    setTheme(next)
  }

  return (
    <div
      role="group"
      aria-label="Theme"
      className="flex items-center justify-between gap-2 text-meta"
    >
      <span className="text-muted select-none">Theme</span>
      <div className="inline-flex rounded-control border border-rule bg-paper p-0.5">
        <button
          type="button"
          aria-pressed={theme === 'light'}
          onClick={() => handleSelect('light')}
          className={`rounded px-2 py-0.5 text-meta transition-colors ${
            theme === 'light'
              ? 'bg-surface font-medium text-ink'
              : 'text-muted hover:text-ink'
          }`}
        >
          Light
        </button>
        <button
          type="button"
          aria-pressed={theme === 'dark'}
          onClick={() => handleSelect('dark')}
          className={`rounded px-2 py-0.5 text-meta transition-colors ${
            theme === 'dark'
              ? 'bg-surface font-medium text-ink'
              : 'text-muted hover:text-ink'
          }`}
        >
          Dark
        </button>
      </div>
    </div>
  )
}
