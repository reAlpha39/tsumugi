import type { JSX } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router'
import { SECTION_GROUPS, type CountKey } from './sections'

export function SettingsNav({
  slug,
  counts,
}: {
  slug: string
  counts: Partial<Record<CountKey, number>>
}): JSX.Element {
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const section = pathname.replace(/\/+$/, '').split('/').pop()

  return (
    <nav aria-label="Settings sections">
      <select
        aria-label="Settings section"
        className="w-full rounded-control border border-rule bg-surface px-2.5 py-2 text-body text-ink xl:hidden"
        value={section}
        onChange={(event) => navigate(`/p/${slug}/settings/${event.target.value}`)}
      >
        {SECTION_GROUPS.map((group) => (
          <optgroup key={group.name} label={group.name}>
            {group.items.map((item) => {
              const count = item.count !== undefined ? counts[item.count] : undefined
              return <option key={item.id} value={item.id}>{item.label}{typeof count === 'number' ? ` (${count})` : ''}</option>
            })}
          </optgroup>
        ))}
      </select>
      <div className="hidden flex-col xl:flex">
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
      </div>
    </nav>
  )
}
