import { describe, expect, test } from 'vitest'
import { project } from '../../test/factories'
import type { LastRun, ProjectOut } from '../../types'
import {
  ENGINE_LABELS,
  pageOf,
  pageWindow,
  SORTS,
  STATUS_TABS,
  doneLines,
  filterProjects,
  lastActivity,
  matchesSearch,
  naturalDir,
  projectStatus,
  sortProjects,
  splitMatch,
  statusCounts,
  waitingProjects,
} from './projectList'

const run = (overrides: Partial<LastRun> = {}): LastRun => ({
  id: 1,
  status: 'done',
  created_at: '2026-10-22T00:00:00Z',
  finished_at: '2026-10-22T01:00:00Z',
  ...overrides,
})

describe('constants', () => {
  test('tabs and sorts are in the documented order', () => {
    expect(STATUS_TABS.map((t) => t.key)).toEqual(['all', 'waiting', 'running', 'progress', 'new', 'done'])
    expect(STATUS_TABS.map((t) => t.label)).toEqual([
      'All',
      'Waiting on you',
      'Running',
      'In progress',
      'Not started',
      'Done',
    ])
    expect(SORTS.map((s) => s.key)).toEqual(['recent', 'title', 'progress', 'lines', 'triage'])
    expect(SORTS.map((s) => s.label)).toEqual(['Last activity', 'Title', 'Progress', 'Lines', 'Triage'])
  })

  test('engine labels', () => {
    expect(ENGINE_LABELS).toEqual({
      kirikiri: 'Kirikiri', bgi: 'BGI', yuris: 'Yu-ris', artemis: 'Artemis', siglus: 'Siglus', advhd: 'AdvHD',
      hibiki: 'Hibiki',
    })
  })
})

describe('doneLines', () => {
  test('adds accepted, reviewed and approved', () => {
    expect(doneLines(project({ accepted: 3, reviewed: 2, approved: 1, translated: 9 }))).toBe(6)
  })
})

describe('projectStatus', () => {
  test('running beats waiting', () => {
    const p = project({ needs_you: 3, translated: 5, total: 10 }, { last_run: run({ status: 'running' }) })
    expect(projectStatus(p)).toBe('running')
  })

  test.each(['paused', 'queued'] as const)('%s counts as running', (status) => {
    expect(projectStatus(project({ total: 10, translated: 5 }, { last_run: run({ status }) }))).toBe('running')
  })

  test('a finished last run does not make it running', () => {
    expect(projectStatus(project({ total: 10, translated: 5 }, { last_run: run({ status: 'done' }) }))).toBe(
      'progress',
    )
  })

  test('triage lines make it waiting', () => {
    expect(projectStatus(project({ needs_you: 1, total: 10, translated: 5 }))).toBe('waiting')
  })

  test('pending proposals make it waiting', () => {
    expect(projectStatus(project({ total: 10, translated: 5 }, { pending_proposals: 2 }))).toBe('waiting')
  })

  test('nothing translated is new', () => {
    expect(projectStatus(project({ translated: 0, total: 0 }))).toBe('new')
  })

  test('every line accepted, reviewed or approved is done', () => {
    expect(projectStatus(project({ total: 10, accepted: 6, reviewed: 2, approved: 2, translated: 10 }))).toBe('done')
  })

  test('partly translated is in progress', () => {
    expect(projectStatus(project({ total: 10, accepted: 3, translated: 5 }))).toBe('progress')
  })

  test('translated but not all accepted is in progress, not done', () => {
    expect(projectStatus(project({ total: 10, accepted: 9, translated: 10 }))).toBe('progress')
  })
})

describe('lastActivity', () => {
  test('takes the newest of the three dates', () => {
    const p = project({}, {
      updated_at: '2026-10-01T00:00:00Z',
      last_run: run({ created_at: '2026-10-02T00:00:00Z', finished_at: '2026-10-03T00:00:00Z' }),
    })
    expect(lastActivity(p)).toBe(Date.parse('2026-10-03T00:00:00Z'))
  })

  test('skips null dates and a missing run', () => {
    const p = project({}, { updated_at: '2026-10-01T00:00:00Z', last_run: run({ finished_at: null }) })
    expect(lastActivity(p)).toBe(Date.parse('2026-10-22T00:00:00Z'))
    expect(lastActivity(project({}, { updated_at: '2026-10-01T00:00:00Z' }))).toBe(Date.parse('2026-10-01T00:00:00Z'))
  })
})

describe('matchesSearch', () => {
  test('matches the developer, case-insensitively', () => {
    expect(matchesSearch(project({}, { developer: 'CIRCUS' }), 'circus')).toBe('developer')
  })

  test('matches the folder', () => {
    const p = project({}, { game_path: 'E:\\Sharing\\Circus\\DC5FL' })
    expect(matchesSearch(p, 'sharing\\circus')).toBe('folder')
  })

  test('title wins over developer and folder', () => {
    const p = project({}, { title: 'Circus', developer: 'Circus', game_path: 'E:\\Circus' })
    expect(matchesSearch(p, 'circus')).toBe('title')
  })

  test('regex characters are plain text', () => {
    expect(matchesSearch(project({}, { title: 'D.C.5 (FL)' }), '(fl')).toBe('title')
  })

  test('no match gives null', () => {
    expect(matchesSearch(project({}, { developer: 'CIRCUS' }), 'zzz')).toBeNull()
  })

  test('an empty or blank query matches as title', () => {
    expect(matchesSearch(project(), '')).toBe('title')
    expect(matchesSearch(project(), '  ')).toBe('title')
  })
})

const mixed = (): ProjectOut[] => [
  project({ total: 10, translated: 5 }, { id: 'a', title: 'Alpha', engine: 'kirikiri' }),
  project({ total: 10, translated: 0 }, { id: 'b', title: 'Beta', engine: 'bgi', developer: 'CIRCUS' }),
  project({ total: 10, translated: 10, accepted: 10 }, { id: 'c', title: 'Gamma', engine: 'bgi' }),
  project({ total: 10, translated: 5, needs_you: 2 }, { id: 'd', title: 'Delta', engine: 'kirikiri' }),
]

describe('filterProjects', () => {
  test('empty filters keep everything', () => {
    expect(filterProjects(mixed(), { q: '', status: 'all', engine: '' })).toHaveLength(4)
  })

  test('combines search, status and engine', () => {
    const list = mixed()
    expect(filterProjects(list, { q: '', status: 'new', engine: '' }).map((p) => p.id)).toEqual(['b'])
    expect(filterProjects(list, { q: '', status: 'all', engine: 'bgi' }).map((p) => p.id)).toEqual(['b', 'c'])
    expect(filterProjects(list, { q: 'circus', status: 'all', engine: 'bgi' }).map((p) => p.id)).toEqual(['b'])
    expect(filterProjects(list, { q: 'circus', status: 'done', engine: 'bgi' })).toEqual([])
  })
})

describe('statusCounts', () => {
  test('counts all and each status', () => {
    expect(statusCounts(mixed())).toEqual({ all: 4, running: 0, waiting: 1, progress: 1, new: 1, done: 1 })
  })

  test('an empty list is all zeros', () => {
    expect(statusCounts([])).toEqual({ all: 0, running: 0, waiting: 0, progress: 0, new: 0, done: 0 })
  })
})

describe('sortProjects', () => {
  test('recent uses the newest of the three dates', () => {
    const oldUpdate = project({}, {
      id: 'x',
      updated_at: '2026-01-01T00:00:00Z',
      last_run: run({ finished_at: '2026-11-01T00:00:00Z' }),
    })
    const newerUpdate = project({}, { id: 'y', updated_at: '2026-10-01T00:00:00Z' })
    expect(sortProjects([newerUpdate, oldUpdate], 'recent').map((p) => p.id)).toEqual(['x', 'y'])
  })

  test('title puts D.C.5 before D.C.5 FL', () => {
    const list = [project({}, { title: 'D.C.5 FL' }), project({}, { title: 'D.C.5' })]
    expect(sortProjects(list, 'title').map((p) => p.title)).toEqual(['D.C.5', 'D.C.5 FL'])
  })

  test('progress is a ratio, descending, and a total of 0 goes last', () => {
    const list = [
      project({ total: 0 }, { id: 'empty' }),
      project({ total: 10, accepted: 2 }, { id: 'low' }),
      project({ total: 4, accepted: 4 }, { id: 'full' }),
    ]
    expect(sortProjects(list, 'progress').map((p) => p.id)).toEqual(['full', 'low', 'empty'])
  })

  test('lines sorts by total, descending', () => {
    const list = [project({ total: 5 }, { id: 'a' }), project({ total: 50 }, { id: 'b' })]
    expect(sortProjects(list, 'lines').map((p) => p.id)).toEqual(['b', 'a'])
  })

  test('natural direction: title ascending, the rest descending', () => {
    expect(naturalDir('title')).toBe('asc')
    for (const key of ['recent', 'progress', 'lines', 'triage'] as const) expect(naturalDir(key)).toBe('desc')
  })

  test('triage sorts by needs_you, descending by default', () => {
    const list = [project({ needs_you: 1 }, { id: 'a' }), project({ needs_you: 9 }, { id: 'b' })]
    expect(sortProjects(list, 'triage').map((p) => p.id)).toEqual(['b', 'a'])
  })

  test('asc and desc reverse every key', () => {
    const list = [
      project({ total: 5, needs_you: 2, accepted: 5 }, { id: 'a', title: 'Alpha', updated_at: '2026-10-01T00:00:00Z' }),
      project({ total: 50, needs_you: 7, accepted: 5 }, { id: 'b', title: 'Beta', updated_at: '2026-11-01T00:00:00Z' }),
    ]
    for (const key of ['recent', 'title', 'progress', 'lines', 'triage'] as const) {
      const asc = sortProjects(list, key, 'asc').map((p) => p.id)
      expect(sortProjects(list, key, 'desc').map((p) => p.id)).toEqual([...asc].reverse())
    }
    expect(sortProjects(list, 'title', 'desc').map((p) => p.id)).toEqual(['b', 'a'])
  })

  test('ties keep the input order in both directions', () => {
    const list = [project({ needs_you: 3 }, { id: 'x' }), project({ needs_you: 3 }, { id: 'y' })]
    expect(sortProjects(list, 'triage', 'asc').map((p) => p.id)).toEqual(['x', 'y'])
    expect(sortProjects(list, 'triage', 'desc').map((p) => p.id)).toEqual(['x', 'y'])
  })

  test('returns a new array and leaves the input alone', () => {
    const list = [project({ total: 5 }, { id: 'a' }), project({ total: 50 }, { id: 'b' })]
    const out = sortProjects(list, 'lines')
    expect(out).not.toBe(list)
    expect(list.map((p) => p.id)).toEqual(['a', 'b'])
  })
})

describe('splitMatch', () => {
  test('splits at the first case-insensitive occurrence', () => {
    expect(splitMatch('E:\\Sharing\\Circus', 'circus')).toEqual(['E:\\Sharing\\', 'Circus', ''])
    expect(splitMatch('abcabc', 'B')).toEqual(['a', 'b', 'cabc'])
  })

  test('no match gives null', () => {
    expect(splitMatch('Circus', 'zzz')).toBeNull()
  })

  test('a blank query gives null', () => {
    expect(splitMatch('Circus', '')).toBeNull()
  })

  test('regex characters are plain text', () => {
    expect(splitMatch('D.C.5 (FL)', '(fl')).toEqual(['D.C.5 ', '(FL', ')'])
  })
})

describe('waitingProjects', () => {
  const at = new Date(2026, 10, 3, 9, 5).toISOString()

  test('one entry per project: runs first, then Triage, then proposals only, each in list order', () => {
    const list = [
      project({}, { id: 'prop', pending_proposals: 2 }),
      project({ needs_you: 1 }, { id: 'tri' }),
      project({}, { id: 'run', last_run: run({ status: 'running', created_at: at }) }),
      project({ needs_you: 5 }, { id: 'all', pending_proposals: 1, last_run: run({ status: 'running', created_at: at }) }),
      project({}, { id: 'idle' }),
    ]
    expect(waitingProjects(list).map((w) => w.project.id)).toEqual(['run', 'all', 'tri', 'prop'])
  })

  test('within Triage the biggest queue comes first, then the most proposals; ties keep list order', () => {
    const list = [
      project({}, { id: 'p2', pending_proposals: 2 }),
      project({ needs_you: 3 }, { id: 't3', pending_proposals: 50 }),
      project({}, { id: 'p9', pending_proposals: 9 }),
      project({ needs_you: 40 }, { id: 't40' }),
      project({ needs_you: 3 }, { id: 't3b' }),
      project({}, { id: 'p2b', pending_proposals: 2 }),
    ]
    expect(waitingProjects(list).map((w) => w.project.id)).toEqual(['t40', 't3', 't3b', 'p9', 'p2', 'p2b'])
  })

  test('a project with a run, Triage lines and proposals carries all three', () => {
    const [all] = waitingProjects([
      project({ needs_you: 5 }, { id: 'all', pending_proposals: 1, last_run: run({ status: 'running', created_at: at }) }),
    ])
    expect(all).toMatchObject({ run: { label: 'Running', started: '09:05' }, triage: 5, proposals: 1 })
  })

  test('paused and queued use their own word; a finished run is no run', () => {
    const list = [
      project({}, { id: 'p', last_run: run({ status: 'paused', created_at: at }) }),
      project({}, { id: 'q', last_run: run({ status: 'queued', created_at: at }) }),
      project({}, { id: 'd', pending_proposals: 3, last_run: run({ status: 'done', created_at: at }) }),
    ]
    expect(waitingProjects(list).map((w) => w.run?.label ?? null)).toEqual(['Paused', 'Queued', null])
  })

  test('a project with nothing waiting is left out', () => {
    expect(waitingProjects([project({ total: 10, translated: 5 }, { last_run: run({ status: 'done' }) })])).toEqual([])
  })
})

describe('pageOf', () => {
  const items = Array.from({ length: 40 }, (_, i) => i + 1)

  test('slices one page and reports its 1-based range', () => {
    expect(pageOf(items, 2, 25)).toEqual({ rows: items.slice(25), page: 2, pages: 2, first: 26, last: 40 })
  })

  test('a page past the end shows the last page', () => {
    expect(pageOf(items, 5, 25).page).toBe(2)
  })

  test('a page below 1 shows page 1', () => {
    expect(pageOf(items, 0, 25)).toMatchObject({ page: 1, first: 1, last: 25 })
  })

  test('an empty list is one empty page', () => {
    expect(pageOf([], 3, 25)).toEqual({ rows: [], page: 1, pages: 1, first: 0, last: 0 })
  })
})

describe('pageWindow', () => {
  test('centres five pages on the current one, with gaps on both sides', () => {
    expect(pageWindow(5, 10)).toEqual({ pages: [3, 4, 5, 6, 7], before: true, after: true })
  })
  test('starts at 1 near the start', () => {
    expect(pageWindow(2, 10)).toEqual({ pages: [1, 2, 3, 4, 5], before: false, after: true })
  })
  test('ends at the last page near the end', () => {
    expect(pageWindow(10, 10)).toEqual({ pages: [6, 7, 8, 9, 10], before: true, after: false })
  })
  test('shows every page when there are five or fewer', () => {
    expect(pageWindow(2, 3)).toEqual({ pages: [1, 2, 3], before: false, after: false })
    expect(pageWindow(1, 1)).toEqual({ pages: [1], before: false, after: false })
  })
})
