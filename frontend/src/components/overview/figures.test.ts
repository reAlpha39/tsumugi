import type { DraftRoute } from '../routes/routesDraft'
import type { OverviewFile } from '../../types'
import { firstRoute, sortScripts, sumOf, untranslated } from './figures'

const file = (id: number, path: string, lines: number, done = 0, drafted = 0, triage = 0): OverviewFile => ({ id, path, lines, done, drafted, triage })
const A = file(1, 'a_10', 90, 12, 70, 0) // 8 untranslated
const B = file(2, 'a_2', 78, 74, 0, 4) // none
const C = file(3, 'b_1', 85, 45, 40, 0) // none, 40 drafted

test('a sum adds the files up, and a line counts once', () => {
  expect(sumOf([A, B, C])).toEqual({ lines: 253, done: 131, drafted: 110, triage: 4 })
  expect(untranslated(sumOf([A, B, C]))).toBe(8)
  expect(sumOf([])).toEqual({ lines: 0, done: 0, drafted: 0, triage: 0 })
})

test('Progress puts the most untranslated first, then the most drafted, then goes by path', () => {
  expect(sortScripts([B, C, A], { key: 'progress', dir: 'desc' })).toEqual([A, C, B])
  expect(sortScripts([A, C, B], { key: 'progress', dir: 'asc' })).toEqual([B, C, A])
  const done = [file(4, 'x_10', 5, 5), file(5, 'x_9', 5, 5)]
  expect(sortScripts(done, { key: 'progress', dir: 'desc' }).map((f) => f.path)).toEqual(['x_9', 'x_10'])
})

test('Drafted and Triage sort by their number, and equal ones go by path both ways', () => {
  expect(sortScripts([B, C, A], { key: 'drafted', dir: 'desc' })).toEqual([A, C, B])
  expect(sortScripts([C, A, B], { key: 'triage', dir: 'desc' })).toEqual([B, A, C])
  expect(sortScripts([C, A, B], { key: 'triage', dir: 'asc' })).toEqual([A, C, B])
})

test('Script keeps the order it was given, and turns it round', () => {
  expect(sortScripts([C, A, B], { key: 'script', dir: 'asc' })).toEqual([C, A, B])
  expect(sortScripts([C, A, B], { key: 'script', dir: 'desc' })).toEqual([B, A, C])
})

const route = (key: number, name: string, scripts: number[], before: number[] = []): DraftRoute => ({ key, name, scripts, before })
const byId = (...files: OverviewFile[]) => new Map(files.map((f) => [f.id, f]))
const LEFT = file(1, 'left', 10, 2) // 8 untranslated
const LESS = file(2, 'less', 10, 4, 0, 3) // 3 untranslated, 3 in Triage
const STUCK = file(3, 'stuck', 10, 5, 2, 0) // 3 untranslated
const DONE = file(4, 'done', 10, 10)
const FILES = byId(LEFT, LESS, STUCK, DONE)

test('the page opens on the route with the most untranslated lines', () => {
  expect(firstRoute([route(0, 'Less', [2]), route(1, 'Left', [1])], FILES)).toBe('Left')
})

test('with as much untranslated, the most in Triage wins', () => {
  expect(firstRoute([route(0, 'Stuck', [3]), route(1, 'Less', [2])], FILES)).toBe('Less')
})

test('else the first in story order, which is not the order of the list', () => {
  expect(firstRoute([route(0, 'Later', [4], [1]), route(1, 'Start', [4])], FILES)).toBe('Start')
})

test('a route without scripts never wins over one with work', () => {
  expect(firstRoute([route(0, 'Empty', [99]), route(1, 'Stuck', [3])], FILES)).toBe('Stuck')
})

test('with nothing left anywhere, a route with lines stands before an empty one, then story order decides', () => {
  const drafted = file(5, 'drafted', 10, 0, 10)
  const routes = [route(0, 'Empty', []), route(1, 'Later', [4], [2]), route(2, 'Drafted', [5])]
  expect(firstRoute(routes, byId(DONE, drafted))).toBe('Drafted')
})

test('no routes give null', () => {
  expect(firstRoute([], FILES)).toBeNull()
})
