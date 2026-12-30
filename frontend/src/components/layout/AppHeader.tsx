import type { JSX, ReactNode } from 'react'
import { Link } from 'react-router'
import { ThemeSwitch } from './ThemeSwitch'

/** `actions` sit left of the theme switch (the Projects page puts Waiting for you there). */
export function AppHeader({ actions }: { actions?: ReactNode } = {}): JSX.Element {
  return (
    <header className="flex h-12 items-center justify-between border-b border-rule bg-surface px-6">
      <Link to="/" className="text-pane font-semibold text-ink">
        Tsumugi
      </Link>
      <div className="flex items-center gap-2">
        {actions}
        <ThemeSwitch />
      </div>
    </header>
  )
}
