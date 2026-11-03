import type { JSX } from 'react'
import { Link } from 'react-router'
import { ThemeSwitch } from './ThemeSwitch'

export function AppHeader(): JSX.Element {
  return (
    <header className="flex h-12 items-center justify-between border-b border-rule bg-surface px-6">
      <Link to="/" className="text-pane font-semibold text-ink">
        Tsumugi
      </Link>
      <ThemeSwitch />
    </header>
  )
}
