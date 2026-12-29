import type { FileOut } from '../../types'
import type { DraftRoute } from './routesDraft'

export const NOT_IN_A_ROUTE = 'Not in a route'

/** What a route is called on the page: a new one has no name yet. */
export const routeLabel = (route: DraftRoute): string => route.name.trim() || 'Unnamed'

const count = (n: number, one: string) => (n === 0 ? '' : `${n.toLocaleString('en-US')} ${n === 1 ? one : `${one}s`}`)

/** "312 lines", or nothing for a script without any. */
export const linesText = (n: number): string => count(n, 'line')
export const scriptsText = (n: number): string => count(n, 'script')

/** "13 scripts, 3,861 lines". */
export const countText = (files: FileOut[]): string =>
  [scriptsText(files.length), linesText(files.reduce((sum, file) => sum + file.lines, 0))].filter(Boolean).join(', ')

/** `a/nana_01.ks.scn` as `a/nana_01`; a dot before a number (`ep1.5`) belongs to the name. */
const withoutExtension = (path: string) => path.replace(/([^/])(?:\.ks)?\.[a-z]\w*$/i, '$1')

/** What each script is shown as, by id: without its extension, unless another script would then look the same. */
export function scriptNames(files: FileOut[]): Map<number, string> {
  const seen = new Map<string, number>()
  for (const file of files) {
    const short = withoutExtension(file.relative_path)
    seen.set(short, (seen.get(short) ?? 0) + 1)
  }
  return new Map(files.map((file) => {
    const short = withoutExtension(file.relative_path)
    return [file.id, seen.get(short) === 1 ? short : file.relative_path]
  }))
}

/** What every name begins with, up to its last `/` or `_`; nothing for a single one. */
export function sharedStart(names: string[]): string {
  if (names.length < 2) return ''
  const [first] = names
  const end = [...first].findIndex((char, i) => names.some((name) => name[i] !== char))
  return first.slice(0, end < 0 ? first.length : end).replace(/[^/_]*$/, '')
}

/** The id of a script's tick box, so the focus can be put on it. */
export const scriptBoxId = (id: number): string => `route-script-${id}`
