export type Theme = 'light' | 'dark'
export type ThemeChoice = Theme | 'system'

export const THEME_KEY = 'gt-theme' // absent means System; index.html reads it the same way

const DARK_QUERY = '(prefers-color-scheme: dark)'

/** The saved choice: Light or Dark, else System. */
export function getThemeChoice(): ThemeChoice {
  try {
    if (typeof localStorage !== 'undefined') {
      const saved = localStorage.getItem(THEME_KEY)
      if (saved === 'light' || saved === 'dark') {
        return saved
      }
    }
  } catch {
    // Storage access failures fall back to system theme
  }
  return 'system'
}

export function systemTheme(): Theme {
  try {
    if (typeof window !== 'undefined' && window.matchMedia?.(DARK_QUERY).matches) {
      return 'dark'
    }
  } catch {
    // matchMedia error falls back to light
  }
  return 'light'
}

export function getInitialTheme(): Theme {
  const choice = getThemeChoice()
  return choice === 'system' ? systemTheme() : choice
}

export function applyTheme(choice: ThemeChoice): void {
  if (typeof document !== 'undefined') {
    document.documentElement.dataset.theme = choice === 'system' ? systemTheme() : choice
  }
  try {
    if (typeof localStorage !== 'undefined') {
      if (choice === 'system') localStorage.removeItem(THEME_KEY)
      else localStorage.setItem(THEME_KEY, choice)
    }
  } catch {
    // Failures to save are ignored
  }
}

/** Calls `onChange` when the OS switches between light and dark; returns the cleanup. */
export function watchSystemTheme(onChange: () => void): () => void {
  const query = typeof window !== 'undefined' ? window.matchMedia?.(DARK_QUERY) : undefined
  if (!query?.addEventListener) return () => {}
  query.addEventListener('change', onChange)
  return () => query.removeEventListener('change', onChange)
}
