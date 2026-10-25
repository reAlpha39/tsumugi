import { Flag, FolderOpen, List, Package, Play, Settings, type LucideIcon } from 'lucide-react'
import { NavLink } from 'react-router'
import type { ProjectOut } from '../../types'

interface Item {
  to: string
  label: string
  icon: LucideIcon
  count?: number
}

const itemClass = ({ isActive }: { isActive: boolean }) =>
  `flex items-center gap-2 h-8 pl-[13px] pr-4 text-body border-l-[3px] ${
    isActive ? 'border-indigo bg-indigo-tint text-indigo font-medium' : 'border-transparent text-ink hover:bg-paper'
  }`

export function NavRail({ slug, project }: { slug: string; project: ProjectOut }) {
  const { total, needs_you } = project.progress
  const items: Item[] = [
    { to: `/p/${slug}/run`, label: 'Run', icon: Play },
    { to: `/p/${slug}/needs-you`, label: 'Needs you', icon: Flag, count: needs_you },
    { to: `/p/${slug}/lines`, label: 'All lines', icon: List },
    { to: `/p/${slug}/patch`, label: 'Patch', icon: Package },
    { to: `/p/${slug}/settings`, label: 'Settings', icon: Settings },
  ]
  const engine = project.engine.charAt(0).toUpperCase() + project.engine.slice(1)

  return (
    <nav aria-label="Project" className="flex w-52 shrink-0 flex-col border-r border-rule bg-surface">
      <div className="border-b border-rule px-4 py-4">
        <h1 className="text-pane font-semibold">{project.title}</h1>
        <p className="text-meta text-muted">
          {engine}, {total.toLocaleString('en-US')} lines
        </p>
      </div>
      <div className="flex flex-col py-2">
        {items.map(({ to, label, icon: Icon, count }) => (
          <NavLink key={to} to={to} className={itemClass}>
            <Icon size={16} aria-hidden="true" />
            <span className="flex-1">{label}</span>
            {count ? <span className="text-meta font-semibold text-ochre-ink">{count}</span> : null}
          </NavLink>
        ))}
      </div>
      <div className="mt-auto border-t border-rule py-2">
        <NavLink to="/" end className={itemClass}>
          <FolderOpen size={16} aria-hidden="true" />
          <span>All projects</span>
        </NavLink>
      </div>
    </nav>
  )
}
