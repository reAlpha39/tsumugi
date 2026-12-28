import type { FileOut, StoryRoute } from '../../types'

/** A route being edited. `before` holds the keys ticked under "Read first", so a rename changes nothing else. */
export interface DraftRoute {
  key: number
  name: string
  before: number[]
  scripts: number[]
}

/** One place up or one place down. */
export type Step = -1 | 1

/** The routes to edit. Scripts the project no longer has are left out: the server refuses them. */
export function makeDraft(routes: StoryRoute[], files: FileOut[], keys: number[] = routes.map((_, i) => i)): DraftRoute[] {
  const known = new Set(files.map((file) => file.id))
  const keyOf = new Map(routes.map((route, i) => [route.name, keys[i]]))
  return routes.map((route, i) => ({
    key: keys[i],
    name: route.name,
    before: route.before.flatMap((name) => keyOf.get(name) ?? []),
    scripts: route.scripts.filter((id) => known.has(id)),
  }))
}

const routeOf = (draft: DraftRoute[], key: number) => draft.find((route) => route.key === key)

/** Every route read before this one: those it reads first, and those they read first. */
export function above(draft: DraftRoute[], key: number): Set<number> {
  const found = new Set<number>()
  const waiting = [key]
  for (let next = waiting.pop(); next !== undefined; next = waiting.pop()) {
    for (const other of routeOf(draft, next)?.before ?? []) {
      if (found.has(other)) continue
      found.add(other)
      waiting.push(other)
    }
  }
  return found
}

/** The ticks of a route that no other tick of it brings along. */
export function nearest(draft: DraftRoute[], key: number): number[] {
  const before = routeOf(draft, key)?.before ?? []
  const brought = new Set(before.flatMap((other) => [...above(draft, other)]))
  return before.filter((other) => !brought.has(other))
}

/** Each route after all it reads first: down one branch to its end, then the next. As `_story_order` in routes.py. */
export function storyOrder(draft: DraftRoute[]): DraftRoute[] {
  const order: DraftRoute[] = []
  const placed = new Set<number>()
  const waiting = draft.filter((route) => route.before.length === 0).reverse()
  for (let next = waiting.pop(); next; next = waiting.pop()) {
    const { key } = next
    order.push(next)
    placed.add(key)
    waiting.push(...draft.filter(({ before }) => before.includes(key) && before.every((other) => placed.has(other))).reverse())
  }
  return order
}

/** What Save sends. "Read first" goes in list order, so the order it was ticked in is no change. */
export const toRoutes = (draft: DraftRoute[]): StoryRoute[] =>
  draft.map(({ key, name, scripts }) => {
    const before = new Set(nearest(draft, key))
    return { name, before: draft.filter((other) => before.has(other.key)).map((other) => other.name), scripts }
  })

const change = (draft: DraftRoute[], key: number, edit: (route: DraftRoute) => Partial<DraftRoute>): DraftRoute[] =>
  draft.map((route) => (route.key === key ? { ...route, ...edit(route) } : route))

/** The list with the item at `from` one place up or down; at the end it is the same list. */
function shift<T>(list: T[], from: number, step: Step): T[] {
  const to = from + step
  if (from < 0 || to < 0 || to >= list.length) return list
  const rest = list.toSpliced(from, 1)
  return rest.toSpliced(to, 0, list[from])
}

/** Adds an empty route that reads `after` first; null adds one that depends on nothing. */
export const addRoute = (draft: DraftRoute[], after: number | null): DraftRoute[] => [
  ...draft,
  { key: Math.max(-1, ...draft.map((route) => route.key)) + 1, name: '', before: after === null ? [] : [after], scripts: [] },
]

export const renameRoute = (draft: DraftRoute[], key: number, name: string): DraftRoute[] => change(draft, key, () => ({ name }))

/** Without the route. Those that read it first now read what it read first. */
export function deleteRoute(draft: DraftRoute[], key: number): DraftRoute[] {
  const instead = routeOf(draft, key)?.before ?? []
  return draft
    .filter((route) => route.key !== key)
    .map((route) => ({ ...route, before: [...new Set(route.before.flatMap((other) => (other === key ? instead : other)))] }))
}

/** Ticks or unticks the route `other` under "Read first" of the route `key`. */
export const setReadFirst = (draft: DraftRoute[], key: number, other: number, on: boolean): DraftRoute[] =>
  change(draft, key, ({ before }) => {
    const rest = before.filter((k) => k !== other)
    return { before: on ? [...rest, other] : rest }
  })

export const moveScript = (draft: DraftRoute[], key: number, script: number, step: Step): DraftRoute[] =>
  change(draft, key, ({ scripts }) => ({ scripts: shift(scripts, scripts.indexOf(script), step) }))

/** Puts the scripts, in the order given, at the end of the route `to`; null takes them out of every route. */
export const moveScripts = (draft: DraftRoute[], scripts: number[], to: number | null): DraftRoute[] =>
  draft.map((route) => {
    const rest = route.scripts.filter((id) => !scripts.includes(id))
    return { ...route, scripts: route.key === to ? [...rest, ...scripts] : rest }
  })

const byName = new Intl.Collator(undefined, { numeric: true }) // `0_2` before `0_10`

/** The scripts in no route, in natural name order. */
export function unrouted(draft: DraftRoute[], files: FileOut[]): FileOut[] {
  const used = new Set(draft.flatMap((route) => route.scripts))
  return files.filter((file) => !used.has(file.id)).sort((a, b) => byName.compare(a.relative_path, b.relative_path))
}
