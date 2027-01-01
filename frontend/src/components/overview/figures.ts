import type { OverviewFile } from '../../types'
import { comparePaths, storyOrder, type DraftRoute } from '../routes/routesDraft'
import type { SortDir } from '../common/SortHeading'

export type Sum = Pick<OverviewFile, 'lines' | 'done' | 'drafted' | 'triage'>

export const sumOf = (files: OverviewFile[]): Sum =>
  files.reduce<Sum>(
    (sum, file) => ({
      lines: sum.lines + file.lines,
      done: sum.done + file.done,
      drafted: sum.drafted + file.drafted,
      triage: sum.triage + file.triage,
    }),
    { lines: 0, done: 0, drafted: 0, triage: 0 },
  )

export const untranslated = (sum: Sum): number => sum.lines - sum.done - sum.drafted - sum.triage

export type SortKey = 'script' | 'progress' | 'drafted' | 'triage'
export interface ScriptSort { key: SortKey; dir: SortDir }

/** What each key compares, the first that differs deciding. */
const COUNTS: Record<Exclude<SortKey, 'script'>, ((file: OverviewFile) => number)[]> = {
  progress: [untranslated, (file) => file.drafted],
  drafted: [(file) => file.drafted],
  triage: [(file) => file.triage],
}

/** `files` stand in the order the Script heading means. The other keys put the most first ('desc'); equal ones go by path. */
export function sortScripts(files: OverviewFile[], { key, dir }: ScriptSort): OverviewFile[] {
  if (key === 'script') return dir === 'asc' ? files : files.toReversed()
  const sign = dir === 'asc' ? 1 : -1
  return files.toSorted((a, b) => {
    const count = COUNTS[key].find((of) => of(a) !== of(b))
    return count ? sign * (count(a) - count(b)) : comparePaths(a.path, b.path)
  })
}

/** The name of the route the page opens on: most untranslated, then most in Triage, then one with lines before one without, then the first in story order. */
export function firstRoute(draft: DraftRoute[], files: Map<number, OverviewFile>): string | null {
  const routes = storyOrder(draft).map(({ name, scripts }) => ({ name, sum: sumOf(scripts.flatMap((id) => files.get(id) ?? [])) }))
  const [first] = routes.toSorted(
    (a, b) => untranslated(b.sum) - untranslated(a.sum) || b.sum.triage - a.sum.triage || Number(b.sum.lines > 0) - Number(a.sum.lines > 0),
  )
  return first?.name ?? null
}
