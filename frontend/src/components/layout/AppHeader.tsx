import type { JSX } from 'react'
import { Link } from 'react-router'
import { ThemeSwitch } from './ThemeSwitch'

export function AppHeader(): JSX.Element {
  return (
    <header className="flex h-12 items-center justify-between border-b border-rule bg-surface px-6">
      <Link to="/" className="flex items-baseline gap-1.5 text-pane font-semibold text-ink">
        Tsumugi{' '}
        <span lang="ja" className="font-normal text-muted">紡ぎ</span>
      </Link>
      <ThemeSwitch />
    </header>
  )
}
