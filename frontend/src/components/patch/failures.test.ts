import { ApiError } from '../../services/api'
import { actionFailure, buildFailure } from './failures'

const fail = (status: number, body: unknown, engine = 'kirikiri') => buildFailure(new ApiError(status, body), 's', engine)

test.each([
  ['kirikiri', 'Import again', 'reimport'],
  ['bgi', 'Extract again', 'get-scripts'],
  ['yuris', 'Extract again', 'get-scripts'],
  ['hibiki', 'Import again', 'get-scripts'],
  ['catsystem2', 'Import again', 'get-scripts'],
  ['nscripter2', 'Import again', 'get-scripts'],
  ['tyranoscript', 'Import again', 'get-scripts'],
])('a stale %s build offers %s', (engine, label, anchor) => {
  expect(fail(409, { detail: 'stale', file: 'scenario/first.ks' }, engine)).toEqual({
    title: 'Settings changed since import',
    detail: 'Changed file: scenario/first.ks',
    fix: { label, to: `/p/s/settings/game#${anchor}` },
  })
})

test('nothing to export offers Pipeline', () => {
  expect(fail(409, { detail: 'nothing_to_export' })).toEqual({
    title: 'Nothing is translated yet',
    fix: { label: 'Open Pipeline', to: '/p/s/pipeline' },
  })
})

test('Shift-JIS refusals list the lines and how many more', () => {
  const lines = Array.from({ length: 20 }, (_, i) => `a.bgi:${i + 1}`)
  expect(fail(422, { detail: 'x', lines, total: 25 })).toEqual({ title: '25 lines hold text Shift-JIS cannot store', lines, more: 5 })
  expect(fail(422, { detail: 'x', lines: ['a.bgi:3'], total: 1 })).toEqual({
    title: '1 line holds text Shift-JIS cannot store',
    lines: ['a.bgi:3'],
  })
})

test.each([
  [424, 'Xp3Pack.exe failed: Unhandled exception.\n  at Main', { title: 'Xp3Pack.exe failed', output: 'Unhandled exception.\n  at Main' }],
  [424, 'VNTextPatch failed on a/b.ast: bad', { title: 'VNTextPatch failed on a/b.ast', output: 'bad' }],
  [424, 'Xp3Pack.exe failed: ', { title: 'Xp3Pack.exe failed' }],
  [424, 'Xp3Pack.exe failed:  Unhandled exception.\n', { title: 'Xp3Pack.exe failed', output: 'Unhandled exception.' }],
  [424, 'siglus-ssu -c failed (exit 1): bad scene', { title: 'siglus-ssu -c failed (exit 1)', output: 'bad scene' }],
  [409, 'the project is busy with an import', { title: 'the project is busy with an import' }],
  [422, 'first\nsecond', { title: 'first', output: 'second' }],
])('%s %j is split into title and output', (status, detail, expected) => {
  expect(fail(status, { detail })).toEqual(expected)
})

test('an error that is not from the server says it was not reached', () => {
  expect(buildFailure(new Error('boom'), 's', 'kirikiri')).toEqual({ title: 'Could not reach the server.' })
})

test('an action failure with no detail uses the fallback', () => {
  expect(actionFailure(new ApiError(500, null), 'The install failed.')).toEqual({ title: 'The install failed.' })
})
