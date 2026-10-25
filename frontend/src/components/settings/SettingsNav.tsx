import type { JSX } from 'react'
import { NavLink } from 'react-router'
import { SECTION_GROUPS, type CountKey } from './sections'

export function SettingsNav({
  slug,
  counts,
}: {
  slug: string
  counts: Partial<Record<CountKey, number>>
}): JSX.Element {
  return (
    <nav aria-label="Settings sections" className="flex flex-col">
      {SECTION_GROUPS.map((group, groupIdx) => (
        <div key={group.name} className={groupIdx > 0 ? 'mt-[18px]' : ''}>
          <div className="px-2.5 pb-1 text-meta font-semibold text-muted">
            {group.name}
          </div>
          <div className="flex flex-col gap-0.5">
            {group.items.map((item) => {
              const count = item.count !== undefined ? counts[item.count] : undefined
              const hasCount = typeof count === 'number'
              return (
                <NavLink
                  key={item.id}
                  to={`/p/${slug}/settings/${item.id}`}
                  className={({ isActive }) =>
                    [
                      'flex h-8 items-center justify-between rounded-control border px-2.5 text-body',
                      isActive
                        ? 'border-rule bg-surface font-medium text-indigo'
                        : 'border-transparent text-ink hover:bg-surface',
                    ].join(' ')
                  }
                >
                  <span>{item.label}</span>
                  {hasCount && (
                    <>
                      {' '}
                      <span className="text-meta text-muted">{count}</span>
                    </>
                  )}
                </NavLink>
              )
            })}
          </div>
        </div>
      ))}
    </nav>
  )
}
