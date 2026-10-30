import { Moon, Sun } from 'lucide-react'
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
    <>
      <button type="button" aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`} title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`} onClick={() => handleSelect(theme === 'dark' ? 'light' : 'dark')} className="flex h-8 items-center justify-center rounded-control text-muted hover:bg-paper xl:hidden">
        {theme === 'dark' ? <Sun size={16} aria-hidden="true" /> : <Moon size={16} aria-hidden="true" />}
      </button>
      <div
        role="group"
        aria-label="Theme"
        className="hidden xl:flex items-center justify-between gap-2 text-meta"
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
    </>
  )
}
