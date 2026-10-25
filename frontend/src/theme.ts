export type Theme = 'light' | 'dark'

export const THEME_KEY = 'gt-theme'

export function getInitialTheme(): Theme {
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

  try {
    if (
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-color-scheme: dark)').matches
    ) {
      return 'dark'
    }
  } catch {
    // matchMedia error falls back to light
  }

  return 'light'
}

export function applyTheme(theme: Theme): void {
  if (typeof document !== 'undefined') {
    document.documentElement.dataset.theme = theme
  }
  try {
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem(THEME_KEY, theme)
    }
  } catch {
    // Failures to save are ignored
  }
}
