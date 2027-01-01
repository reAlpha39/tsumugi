import { useState, type JSX } from 'react'
import type { OverviewFile, StoryRoute } from '../../types'
import { comparePaths, makeDraft } from '../routes/routesDraft'
import { firstRoute } from './figures'
import { RouteMap } from './RouteMap'
import { ScriptTable } from './ScriptTable'

/** The route map and the scripts of the picked route; without routes, only the scripts of the whole game. */
export function GamePanel({ slug, files, routes }: { slug: string; files: OverviewFile[]; routes: StoryRoute[] }): JSX.Element {
  // A script without lines is in no list and no count; `makeDraft` also drops the scripts that are gone.
  const listed = files.filter((file) => file.lines > 0)
  const draft = makeDraft(routes, listed)
  const byId = new Map(listed.map((file) => [file.id, file]))
  const taken = new Set(draft.flatMap((route) => route.scripts))
  const rest = listed.filter((file) => !taken.has(file.id)).toSorted((a, b) => comparePaths(a.path, b.path))

  // A route's name, null for the scripts in no route, undefined while there are no routes.
  const [chosen, setChosen] = useState<string | null>()
  const isThere = chosen === null ? rest.length > 0 : draft.some((route) => route.name === chosen)
  const picked = draft.length === 0 ? undefined : isThere ? chosen : firstRoute(draft, byId)
  // Kept, so that a later read does not move it (React's way to adjust state while rendering).
  if (picked !== chosen) setChosen(picked)

  const route = draft.find(({ name }) => name === picked)
  return (
    <>
      {draft.length > 0 && <RouteMap slug={slug} draft={draft} files={byId} restCount={rest.length} picked={picked ?? null} onPick={setChosen} />}
      {route ? (
        <ScriptTable key={`route:${route.name}`} slug={slug} title={route.name} files={route.scripts.flatMap((id) => byId.get(id) ?? [])} isStory empty="No lines in this route." />
      ) : (
        <ScriptTable key={draft.length ? 'rest' : 'all'} slug={slug} title={draft.length ? 'Not in a route' : 'Scripts'} files={rest} isStory={false} empty="No script files yet." />
      )}
    </>
  )
}
