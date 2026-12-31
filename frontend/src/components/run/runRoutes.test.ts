import { describe, expect, test } from 'vitest'

import type { RunRoutes, ScriptCount, StoryRoute } from '../../types'
import { keepOpen, OTHER, runRows, scopeOf, tick, untick, type RunOptions, type RunRow } from './runRoutes'

const OFF: RunOptions = { review: false, polish: false }

const count = (id: number, left = 0, more: Partial<ScriptCount> = {}): ScriptCount =>
  ({ id, left, review: 0, polish: 0, both: 0, blocks: false, ...more })

const route = (name: string, scripts: number[], ...before: string[]): StoryRoute => ({ name, before, scripts })

const answer = (routes: StoryRoute[], scripts: ScriptCount[], route_review = true): RunRoutes =>
  ({ routes, scripts, route_review })

// keys: Common 0, Aki 1, Epilogue 2
const CHAIN = [route('Common', [1]), route('Aki', [2, 10], 'Common'), route('Epilogue', [3], 'Aki')]

const chain = (common: ScriptCount, routeReview = true) =>
  answer(CHAIN, [common, count(2, 20), count(3, 5), count(10, 1)], routeReview)

const BLOCKED = chain(count(1, 100, { blocks: true }))
// Common and Aki hold back what comes after them
const TWO_BLOCK = answer(CHAIN, [
  count(1, 100, { blocks: true }), count(2, 20, { blocks: true }), count(3, 5), count(10, 1),
])

const COMMON = { key: 0, name: 'Common' }
const names = (rows: RunRow[]) => rows.map((row) => row.name)

describe('runRows', () => {
  test('a route waits for every unfinished route read before it, directly or further back', () => {
    const rows = runRows(BLOCKED, OFF)

    expect(rows.ready).toEqual([{ key: 0, name: 'Common', lines: 100, needs: [] }])
    expect(rows.waiting).toEqual([
      { key: 1, name: 'Aki', lines: 21, needs: [COMMON] },
      { key: 2, name: 'Epilogue', lines: 5, needs: [COMMON] },
    ])
    expect(rows.finished).toEqual([])
    expect(rows.total).toBe(126)
  })

  test('needs are listed in the order of the routes, not in the order they are found', () => {
    expect(runRows(TWO_BLOCK, OFF).waiting[1].needs).toEqual([COMMON, { key: 1, name: 'Aki' }])
  })

  test('a finished first route holds nothing back', () => {
    const rows = runRows(chain(count(1)), OFF)

    expect(names(rows.ready)).toEqual(['Aki', 'Epilogue'])
    expect(rows.waiting).toEqual([])
    expect(names(rows.finished)).toEqual(['Common'])
  })

  test('a finished route in the middle is finished, and what comes after still waits for the first', () => {
    const rows = runRows(answer(CHAIN, [count(1, 100, { blocks: true }), count(2), count(3, 5), count(10)]), OFF)

    expect(names(rows.finished)).toEqual(['Aki'])
    expect(rows.waiting).toEqual([{ key: 2, name: 'Epilogue', lines: 5, needs: [COMMON] }])
  })

  test('with Read-through off no route waits', () => {
    const rows = runRows(chain(count(1, 100, { blocks: true }), false), OFF)

    expect(names(rows.ready)).toEqual(['Common', 'Aki', 'Epilogue'])
    expect(rows.ready.flatMap((row) => row.needs)).toEqual([])
    expect(rows.waiting).toEqual([])
  })

  test.each([
    ['neither option', OFF, 10],
    ['Review accepted lines', { review: true, polish: false }, 13],
    ['Polish accepted lines', { review: false, polish: true }, 14],
    ['both options', { review: true, polish: true }, 15],
  ])('%s: the lines of every script are summed', (_, options, lines) => {
    const more = { review: 3, polish: 4, both: 5 }
    const rows = runRows(answer([route('Aki', [1, 2])], [count(1, 6, more), count(2, 4)]), options)

    expect(rows.ready[0].lines).toBe(lines)
    expect(rows.total).toBe(lines)
  })

  test('a route without scripts the project has is left out, and still carries the chain', () => {
    const routes = [route('Common', [1]), route('Aki', [99], 'Common'), route('Epilogue', [3], 'Aki')]
    const rows = runRows(answer(routes, [count(1, 7, { blocks: true }), count(3, 5)]), OFF)

    expect([...rows.ready, ...rows.waiting, ...rows.finished].map((row) => row.name)).toEqual(['Common', 'Epilogue'])
    expect(rows.waiting).toEqual([{ key: 2, name: 'Epilogue', lines: 5, needs: [COMMON] }])
  })

  test('the scripts in no route are the last ready row', () => {
    const rows = runRows(answer([route('Common', [1])], [count(1, 7), count(4, 2), count(5, 3)]), OFF)

    expect(rows.ready[1]).toEqual({ key: OTHER, name: 'Scripts not in a route', lines: 5, needs: [] })
    expect(rows.total).toBe(12)
  })

  test('the scripts in no route are left out when they have no lines', () => {
    const rows = runRows(answer([route('Common', [1])], [count(1, 7), count(4)]), OFF)

    expect(names(rows.ready)).toEqual(['Common'])
    expect(rows.finished).toEqual([])
  })
})

describe('ticking', () => {
  const rows = runRows(TWO_BLOCK, OFF)

  test('ticking a route ticks all it needs', () => {
    const before = new Set<number>()

    expect(tick(rows, before, 2)).toEqual(new Set([0, 1, 2]))
    expect(before.size).toBe(0)
  })

  test('unticking a route unticks every route that needs it', () => {
    const before = new Set([0, 1, 2, OTHER])

    expect(untick(rows, before, 0)).toEqual(new Set([OTHER]))
    expect(before.size).toBe(4)
  })

  test('unticking a route leaves what it needs ticked', () => {
    expect(untick(rows, new Set([0, 1, 2]), 2)).toEqual(new Set([0, 1]))
  })

  test('turning an option off drops the tick of a route with no lines left without it', () => {
    const data = answer([route('Common', [1]), route('Aki', [2])], [count(1, 0, { review: 2 }), count(2, 3)])
    const on = runRows(data, { review: true, polish: false })
    const ticked = tick(on, tick(on, new Set(), 0), 1)

    expect(keepOpen(on, ticked)).toEqual(new Set([0, 1]))
    expect(keepOpen(runRows(data, OFF), ticked)).toEqual(new Set([1]))
    expect(ticked.size).toBe(2)
  })

  test('a route that waits keeps its tick', () => {
    expect(keepOpen(rows, new Set([0, 1, 2]))).toEqual(new Set([0, 1, 2]))
  })
})

describe('scopeOf', () => {
  const data = answer(
    [route('Common', [10, 99]), route('Aki', [2])],
    [count(2, 1), count(4, 1), count(10, 1), count(11)],
  )

  test('the whole game sends no scripts', () => {
    expect(scopeOf(data, new Set([0]), true)).toEqual({})
  })

  test('ticked routes send all their scripts the project has, ascending', () => {
    expect(scopeOf(data, new Set([0, 1]), false)).toEqual({ file_ids: [2, 10] })
  })

  test('the scripts in no route are all of them, those without lines too', () => {
    expect(scopeOf(data, new Set([OTHER]), false)).toEqual({ file_ids: [4, 11] })
    expect(scopeOf(data, new Set([0, OTHER]), false)).toEqual({ file_ids: [4, 10, 11] })
  })

  test('nothing ticked is no script, never the whole game', () => {
    expect(scopeOf(data, new Set(), false)).toEqual({ file_ids: [] })
  })
})
