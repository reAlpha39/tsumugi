import type { FileOut, StoryRoute } from '../../types'

/** Five scripts, one of them (`extra`) in no route. */
export const FILES: FileOut[] = [
  [1, 'prologue.ks.scn', 2692],
  [2, 'nana_a_01.ks.scn', 312],
  [3, 'nana_a_02.ks.scn', 298],
  [4, 'nana_a_03.ks.scn', 1],
  [5, 'extra.ks.scn', 40],
].map(([id, path, lines]) => ({ id: Number(id), relative_path: String(path), lines: Number(lines), by_status: {}, triage: 0 }))

export const ROUTES: StoryRoute[] = [
  { name: 'Prologue', before: [], scripts: [1] },
  { name: 'Nana A', before: ['Prologue'], scripts: [2, 3, 4] },
  { name: 'Ran A', before: [], scripts: [] },
]
