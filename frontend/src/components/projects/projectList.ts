import type { ProjectOut } from '../../types'

export type ProjectStatus = 'running' | 'waiting' | 'progress' | 'new' | 'done'
export type SortKey = 'recent' | 'title' | 'progress' | 'lines' | 'triage'
export type SortDir = 'asc' | 'desc'
export type StatusFilter = 'all' | ProjectStatus

export const STATUS_TABS: { key: StatusFilter; label: string }[] = [
  { key: 'all', label: 'All' },
  { key: 'waiting', label: 'Waiting on you' },
  { key: 'running', label: 'Running' },
  { key: 'progress', label: 'In progress' },
  { key: 'new', label: 'Not started' },
  { key: 'done', label: 'Done' },
]

export const SORTS: { key: SortKey; label: string }[] = [
  { key: 'recent', label: 'Last activity' },
  { key: 'title', label: 'Title' },
  { key: 'progress', label: 'Progress' },
  { key: 'lines', label: 'Lines' },
  { key: 'triage', label: 'Triage' },
]

export const ENGINE_LABELS: Record<string, string> = {
  kirikiri: 'Kirikiri',
  bgi: 'BGI',
  yuris: 'Yu-ris',
  artemis: 'Artemis',
  siglus: 'Siglus',
  hibiki: 'Hibiki',
  advhd: 'AdvHD',
}

const RUNNING_STATUSES = ['running', 'queued', 'paused']

export function doneLines(p: ProjectOut): number {
  return p.progress.accepted + p.progress.reviewed + p.progress.approved
}

export function projectStatus(p: ProjectOut): ProjectStatus {
  if (p.last_run && RUNNING_STATUSES.includes(p.last_run.status)) return 'running'
  if (p.progress.needs_you > 0 || p.pending_proposals > 0) return 'waiting'
  if (p.progress.translated === 0) return 'new'
  if (doneLines(p) >= p.progress.total) return 'done'
  return 'progress'
}

export function lastActivity(p: ProjectOut): number {
  const times = [p.last_run?.finished_at, p.last_run?.created_at, p.updated_at]
    .map((d) => (d ? Date.parse(d) : NaN))
    .filter((t) => !Number.isNaN(t))
  return times.length ? Math.max(...times) : 0
}

export function matchesSearch(p: ProjectOut, query: string): 'title' | 'developer' | 'folder' | null {
  const q = query.trim().toLowerCase()
  if (!q) return 'title'
  if (p.title.toLowerCase().includes(q)) return 'title'
  if (p.developer?.toLowerCase().includes(q)) return 'developer'
  if (p.game_path.toLowerCase().includes(q)) return 'folder'
  return null
}

export function filterProjects(
  list: ProjectOut[],
  f: { q: string; status: StatusFilter; engine: string },
): ProjectOut[] {
  return list.filter(
    (p) =>
      matchesSearch(p, f.q) !== null &&
      (f.status === 'all' || projectStatus(p) === f.status) &&
      (!f.engine || p.engine === f.engine),
  )
}

export function statusCounts(list: ProjectOut[]): Record<StatusFilter, number> {
  const counts: Record<StatusFilter, number> = { all: list.length, running: 0, waiting: 0, progress: 0, new: 0, done: 0 }
  for (const p of list) counts[projectStatus(p)] += 1
  return counts
}

function doneRatio(p: ProjectOut): number {
  return p.progress.total > 0 ? doneLines(p) / p.progress.total : 0
}

/** Ascending order of each sort key. */
const ASCENDING: Record<SortKey, (a: ProjectOut, b: ProjectOut) => number> = {
  recent: (a, b) => lastActivity(a) - lastActivity(b),
  title: (a, b) => a.title.localeCompare(b.title, 'ja'),
  progress: (a, b) => doneRatio(a) - doneRatio(b),
  lines: (a, b) => a.progress.total - b.progress.total,
  triage: (a, b) => a.progress.needs_you - b.progress.needs_you,
}

/** The direction a sort takes first: titles A to Z, everything else largest or newest first. */
export function naturalDir(key: SortKey): SortDir {
  return key === 'title' ? 'asc' : 'desc'
}

/** A sorted copy; ties keep the order of `list` in both directions. */
export function sortProjects(list: ProjectOut[], key: SortKey, dir: SortDir = naturalDir(key)): ProjectOut[] {
  const sign = dir === 'asc' ? 1 : -1
  return [...list].sort((a, b) => sign * ASCENDING[key](a, b))
}

export function splitMatch(text: string, query: string): [before: string, match: string, after: string] | null {
  const q = query.trim().toLowerCase()
  if (!q) return null
  const at = text.toLowerCase().indexOf(q)
  if (at < 0) return null
  return [text.slice(0, at), text.slice(at, at + q.length), text.slice(at + q.length)]
}

export interface WaitingProject {
  project: ProjectOut
  /** The run going now: Running, Paused or Queued, and its local start time. */
  run: { label: string; started: string } | null
  triage: number
  proposals: number
}

const RUN_LABELS: Record<string, string> = { running: 'Running', paused: 'Paused', queued: 'Queued' }

function startedAt(iso: string): string {
  const d = new Date(iso)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${pad(d.getHours())}:${pad(d.getMinutes())}`
}

/** One entry per project that waits on the owner: runs first, then the biggest Triage queues, then the most proposals. */
export function waitingProjects(list: ProjectOut[]): WaitingProject[] {
  const entries = list.map((p): WaitingProject => {
    const r = p.last_run
    const run = r && RUNNING_STATUSES.includes(r.status) ? { label: RUN_LABELS[r.status], started: startedAt(r.created_at) } : null
    return { project: p, run, triage: p.progress.needs_you, proposals: p.pending_proposals }
  })
  const rank = (w: WaitingProject) => (w.run ? 0 : w.triage > 0 ? 1 : w.proposals > 0 ? 2 : 3)
  // Within a group the biggest count first; a run keeps list order.
  const size = (w: WaitingProject) => (w.run ? 0 : w.triage > 0 ? w.triage : w.proposals)
  return entries.filter((w) => rank(w) < 3).sort((a, b) => rank(a) - rank(b) || size(b) - size(a))
}

export const PAGE_SIZES = [10, 25, 50, 100] as const
export const DEFAULT_PAGE_SIZE = 25

export interface Page<T> {
  rows: T[]
  page: number
  pages: number
  /** 1-based positions of the first and last row shown; both 0 when there is none. */
  first: number
  last: number
}

/** One page of the list. A page past the end shows the last page, one below 1 the first. */
export function pageOf<T>(items: T[], page: number, size: number): Page<T> {
  const pages = Math.max(1, Math.ceil(items.length / size))
  const current = Math.min(Math.max(1, page), pages)
  const start = (current - 1) * size
  const rows = items.slice(start, start + size)
  return { rows, page: current, pages, first: rows.length ? start + 1 : 0, last: start + rows.length }
}

const WINDOW = 5

/** The page numbers the pager shows around `page`, and whether pages lie hidden before or after them. */
export function pageWindow(page: number, pages: number): { pages: number[]; before: boolean; after: boolean } {
  const start = Math.max(1, Math.min(page - Math.floor(WINDOW / 2), pages - WINDOW + 1))
  const end = Math.min(pages, start + WINDOW - 1)
  return { pages: Array.from({ length: end - start + 1 }, (_, i) => start + i), before: start > 1, after: end < pages }
}
