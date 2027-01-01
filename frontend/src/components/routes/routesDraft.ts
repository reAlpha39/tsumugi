import type { FileOut, ReadFirstLink, StoryRoute } from '../../types'

/** A route being edited. `before` holds the keys added under "Read before", so a rename changes nothing else. */
export interface DraftRoute {
  key: number
  name: string
  before: number[]
  scripts: number[]
}

/** The routes to edit. Scripts the project no longer has are left out: the server refuses them. */
export function makeDraft(routes: StoryRoute[], files: { id: number }[], keys: number[] = routes.map((_, i) => i)): DraftRoute[] {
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

/** What was added to a route and no other route of its list brings along. */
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

/** What Save sends. What is read before goes in list order, so the order it was added in is no change. */
export const toRoutes = (draft: DraftRoute[]): StoryRoute[] =>
  draft.map(({ key, name, scripts }) => {
    const before = new Set(nearest(draft, key))
    return { name, before: draft.filter((other) => before.has(other.key)).map((other) => other.name), scripts }
  })

const change = (draft: DraftRoute[], key: number, edit: (route: DraftRoute) => Partial<DraftRoute>): DraftRoute[] =>
  draft.map((route) => (route.key === key ? { ...route, ...edit(route) } : route))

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

/** Adds the route `other` to those read before the route `key`, or removes it. */
export const setReadFirst = (draft: DraftRoute[], key: number, other: number, on: boolean): DraftRoute[] =>
  change(draft, key, ({ before }) => {
    const rest = before.filter((k) => k !== other)
    return { before: on ? [...rest, other] : rest }
  })

/** Why a route reads another one first: a line of it that takes the other one for granted. */
export interface Reason extends Pick<ReadFirstLink, 'line_id' | 'quote' | 'why'> {
  key: number
  other: number
}

/** The links as keys of the draft, which a later rename does not change. */
export const toReasons = (draft: DraftRoute[], links: ReadFirstLink[]): Reason[] => {
  const keyOf = new Map(draft.map((route) => [route.name.trim(), route.key]))
  return links.flatMap(({ route, reads, ...rest }) => {
    const [key, other] = [keyOf.get(route), keyOf.get(reads)]
    return key === undefined || other === undefined ? [] : [{ key, other, ...rest }]
  })
}

/** Puts a script at the place `to` of its route. A place the route does not have changes nothing. */
export const moveScript = (draft: DraftRoute[], key: number, script: number, to: number): DraftRoute[] =>
  change(draft, key, ({ scripts }) => (
    to < 0 || to >= scripts.length ? {} : { scripts: scripts.filter((id) => id !== script).toSpliced(to, 0, script) }
  ))

/** Puts the scripts, in the order given, at the end of the route `to`; null takes them out of every route. */
export const moveScripts = (draft: DraftRoute[], scripts: number[], to: number | null): DraftRoute[] =>
  draft.map((route) => {
    const rest = route.scripts.filter((id) => !scripts.includes(id))
    return { ...route, scripts: route.key === to ? [...rest, ...scripts] : rest }
  })

const byName = new Intl.Collator(undefined, { numeric: true }) // `0_2` before `0_10`
export const comparePaths = byName.compare

/** The scripts in no route, in natural name order. */
export function unrouted(draft: DraftRoute[], files: FileOut[]): FileOut[] {
  const used = new Set(draft.flatMap((route) => route.scripts))
  return files.filter((file) => !used.has(file.id)).sort((a, b) => byName.compare(a.relative_path, b.relative_path))
}
