import { useCallback, useEffect, useMemo, useState, type JSX } from 'react'
import { Outlet, useParams } from 'react-router'
import { SettingsNav } from '../components/settings/SettingsNav'
import type { CountKey } from '../components/settings/sections'
import type { SettingsContext } from '../components/settings/settingsContext'
import { useShellRefresh } from '../context'
import { getCharacters, getGlossary } from '../services/api'

function SettingsLayout({ slug }: { slug: string }): JSX.Element {
  const shellRefresh = useShellRefresh()
  const [counts, setCounts] = useState<Partial<Record<CountKey, number>>>({})

  useEffect(() => {
    let current = true
    getCharacters(slug).then(
      (chars) => {
        if (current) setCounts((prev) => ({ ...prev, characters: chars.length }))
      },
      () => {},
    )
    getGlossary(slug).then(
      (terms) => {
        if (current) setCounts((prev) => ({ ...prev, glossary: terms.length }))
      },
      () => {},
    )
    return () => {
      current = false
    }
  }, [slug])

  const setCount = useCallback((key: CountKey, count: number) => {
    setCounts((prev) => (prev[key] === count ? prev : { ...prev, [key]: count }))
  }, [])

  const setDirty = useCallback((_dirty: boolean) => {}, [])

  const context = useMemo<SettingsContext>(
    () => ({
      refresh: shellRefresh,
      setDirty,
      setCount,
    }),
    [shellRefresh, setDirty, setCount],
  )

  return (
    <div className="flex h-full min-h-0 flex-col gap-3.5 p-5">
      <h2 className="text-page font-semibold">Settings</h2>
      <div className="grid min-h-0 flex-1 grid-cols-[232px_minmax(0,1fr)] gap-5">
        <SettingsNav slug={slug} counts={counts} />
        <Outlet context={context} />
      </div>
    </div>
  )
}

export function SettingsPage(): JSX.Element {
  const { slug = '' } = useParams<{ slug: string }>()
  return <SettingsLayout key={slug} slug={slug} />
}
