import {
  ClipboardCheck,
  Clock,
  Flag,
  FolderOpen,
  List,
  Package,
  Play,
  Settings,
  SlidersHorizontal,
  type LucideIcon,
} from 'lucide-react'
import { NavLink, useLocation } from 'react-router'
import type { ProjectOut } from '../../types'
import { RunCard } from './RunCard'
import { ThemeSwitch } from './ThemeSwitch'
import { useRunStatus } from './useRunStatus'

interface Item {
  to: string
  label: string
  icon: LucideIcon
  count?: number
}

const itemClass = ({ isActive }: { isActive: boolean }) =>
  `flex h-8 items-center gap-2 rounded-control px-2.5 text-body ${
    isActive ? 'bg-indigo-tint text-indigo font-medium' : 'text-muted hover:bg-paper'
  }`

export function NavRail({ slug, project }: { slug: string; project: ProjectOut }) {
  const { pathname } = useLocation()
  const status = useRunStatus(slug, pathname)
  const { needs_you } = project.progress

  const items: Item[] = [
    { to: `/p/${slug}/run`, label: 'Run', icon: Play },
    { to: `/p/${slug}/needs-you`, label: 'Needs you', icon: Flag, count: needs_you },
    { to: `/p/${slug}/spot-check`, label: 'Spot-check', icon: ClipboardCheck },
    { to: `/p/${slug}/setup`, label: 'Setup', icon: SlidersHorizontal },
    { to: `/p/${slug}/lines`, label: 'All lines', icon: List },
    { to: `/p/${slug}/patch`, label: 'Patch', icon: Package },
    { to: `/p/${slug}/logs`, label: 'Logs', icon: Clock },
    { to: `/p/${slug}/settings`, label: 'Settings', icon: Settings },
  ]

  const showRunCard = !pathname.startsWith(`/p/${slug}/run`)

  return (
    <nav aria-label="Project" className="flex w-52 shrink-0 flex-col border-r border-rule bg-surface">
      <div className="px-4 py-4">
        <h1 className="text-pane font-semibold">{project.title}</h1>
      </div>
      <div className="flex flex-col gap-0.5 px-2">
        {items.map(({ to, label, icon: Icon, count }) => (
          <NavLink key={to} to={to} className={itemClass}>
            <Icon size={16} aria-hidden="true" />
            <span className="flex-1">{label}</span>
            {count && count > 0 ? (
              <span className="min-w-5 rounded-full bg-ochre-tint px-1.5 text-center text-meta font-semibold text-ochre-ink">
                {count}
              </span>
            ) : null}
          </NavLink>
        ))}
      </div>
      <div className="mt-auto flex flex-col gap-2 border-t border-rule px-2 py-2">
        {showRunCard ? <RunCard slug={slug} status={status} /> : null}
        <NavLink to="/" end className={itemClass}>
          <FolderOpen size={16} aria-hidden="true" />
          <span>All projects</span>
        </NavLink>
        <ThemeSwitch />
      </div>
    </nav>
  )
}
