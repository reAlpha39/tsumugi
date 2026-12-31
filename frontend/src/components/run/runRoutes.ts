import type { RunRoutes, RunScope, ScriptCount } from '../../types'
import { above, makeDraft, type DraftRoute } from '../routes/routesDraft'

/** The row of the scripts in no route. A route's key is its index in `routes`. */
export const OTHER = -1

export interface RunOptions { review: boolean; polish: boolean }

export interface RunRow {
  key: number
  name: string
  lines: number
  needs: { key: number; name: string }[] // the routes to run before this one
}

export interface RunRows {
  ready: RunRow[]
  waiting: RunRow[]
  finished: RunRow[] // no lines left, so no box
  total: number
}

/** The routes, and the scripts in none as one more, with only scripts the server counted. */
function groups({ routes, scripts }: RunRoutes) {
  const draft = makeDraft(routes, scripts)
  const routed = new Set(draft.flatMap((route) => route.scripts))
  const other: DraftRoute = {
    key: OTHER, name: 'Scripts not in a route', before: [], scripts: scripts.flatMap(({ id }) => (routed.has(id) ? [] : [id])),
  }
  return { draft, all: [...draft, other] }
}

const linesOf = (script: ScriptCount, { review, polish }: RunOptions) =>
  script.left + (review && polish ? script.both : review ? script.review : polish ? script.polish : 0)

const sum = (values: number[]) => values.reduce((total, value) => total + value, 0)

export function runRows(answer: RunRoutes, options: RunOptions): RunRows {
  const { draft, all } = groups(answer)
  const lines = new Map(answer.scripts.map((script) => [script.id, linesOf(script, options)]))
  const blocking = new Set(answer.scripts.flatMap((script) => (script.blocks ? [script.id] : [])))
  const holding = answer.route_review ? draft.filter((route) => route.scripts.some((id) => blocking.has(id))) : []
  const rows = all.filter((route) => route.scripts.length > 0).map((route): RunRow => {
    const before = above(draft, route.key)
    return {
      key: route.key,
      name: route.name,
      lines: sum(route.scripts.map((id) => lines.get(id) ?? 0)),
      needs: holding.filter(({ key }) => before.has(key)).map(({ key, name }) => ({ key, name })),
    }
  })
  const open = rows.filter((row) => row.lines > 0)
  return {
    ready: open.filter((row) => row.needs.length === 0),
    waiting: open.filter((row) => row.needs.length > 0),
    finished: rows.filter((row) => row.lines === 0 && row.key !== OTHER),
    total: sum([...lines.values()]),
  }
}

/** The rows that have a box. */
export const boxed = ({ ready, waiting }: RunRows) => [...ready, ...waiting]

export function tick(rows: RunRows, ticked: ReadonlySet<number>, key: number): Set<number> {
  const needs = boxed(rows).find((row) => row.key === key)?.needs ?? []
  return new Set([...ticked, key, ...needs.map((need) => need.key)])
}

/** Also unticks every row that needs this one; `needs` holds the whole chain, so one pass does it. */
export function untick(rows: RunRows, ticked: ReadonlySet<number>, key: number): Set<number> {
  const needing = new Set(boxed(rows).filter((row) => row.needs.some((need) => need.key === key)).map((row) => row.key))
  return new Set([...ticked].filter((other) => other !== key && !needing.has(other)))
}

/** Drops the ticks of rows that no longer have a box. */
export function keepOpen(rows: RunRows, ticked: ReadonlySet<number>): Set<number> {
  const open = new Set(boxed(rows).map((row) => row.key))
  return new Set([...ticked].filter((key) => open.has(key)))
}

export function scopeOf(answer: RunRoutes, ticked: ReadonlySet<number>, whole: boolean): RunScope {
  if (whole) return {}
  const ids = groups(answer).all.filter((route) => ticked.has(route.key)).flatMap((route) => route.scripts)
  return { file_ids: ids.toSorted((a, b) => a - b) }
}
