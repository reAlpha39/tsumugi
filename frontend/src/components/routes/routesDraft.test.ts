import type { FileOut, StoryRoute } from '../../types'
import {
  addRoute, deleteRoute, makeDraft, moveRoute, moveScript, moveScripts, renameRoute, setReadFirst, toRoutes, unrouted,
} from './routesDraft'

const file = (id: number, relative_path = `s_${id}.ks`): FileOut => ({ id, relative_path, lines: 10, by_status: {}, triage: 0 })
const files = [1, 2, 3, 4, 5, 6].map((id) => file(id))

const saved: StoryRoute[] = [
  { name: 'Prologue', before: [], scripts: [1] },
  { name: 'Nana A', before: ['Prologue'], scripts: [2, 3, 4] },
  { name: 'Ran A', before: ['Prologue', 'Nana A'], scripts: [5] },
]
const draft = makeDraft(saved, files)
const [prologue, nana, ran] = draft.map((route) => route.key)
const scriptsOf = (routes: ReturnType<typeof makeDraft>, key: number) => routes.find((route) => route.key === key)?.scripts

describe('makeDraft and toRoutes', () => {
  test('a draft written back is what was saved', () => {
    expect(toRoutes(draft)).toEqual(saved)
  })

  test('Read first holds the keys of the routes, each key once', () => {
    expect(new Set([prologue, nana, ran]).size).toBe(3)
    expect(draft[2].before).toEqual([prologue, nana])
  })

  test('a script the project no longer has is left out', () => {
    const gone = makeDraft([{ name: 'Nana A', before: [], scripts: [2, 99, 3] }], files)
    expect(toRoutes(gone)).toEqual([{ name: 'Nana A', before: [], scripts: [2, 3] }])
  })

  test('the keys of the draft before it can be kept', () => {
    const kept = makeDraft(saved, files, [7, 3, 5])
    expect(kept.map((route) => route.key)).toEqual([7, 3, 5])
    expect(kept[2].before).toEqual([7, 3])
    expect(toRoutes(kept)).toEqual(saved)
  })

  test('Read first is written in story order, whatever order it was ticked in', () => {
    const again = setReadFirst(setReadFirst(draft, ran, prologue, false), ran, prologue, true)
    expect(toRoutes(again)).toEqual(saved)
  })
})

describe('routes', () => {
  test('a new route is empty, stands last and has a key of its own', () => {
    const added = addRoute(draft)
    expect(added.slice(0, 3)).toEqual(draft)
    expect(added[3]).toMatchObject({ name: '', before: [], scripts: [] })
    expect([prologue, nana, ran]).not.toContain(added[3].key)
    expect(addRoute([])).toHaveLength(1)
  })

  test('a renamed route is still read first by the others', () => {
    expect(toRoutes(renameRoute(draft, prologue, 'Opening')).map((route) => [route.name, route.before])).toEqual([
      ['Opening', []],
      ['Nana A', ['Opening']],
      ['Ran A', ['Opening', 'Nana A']],
    ])
  })

  test('a deleted route is read first by nobody, and its scripts are in no route', () => {
    const left = deleteRoute(draft, nana)
    expect(toRoutes(left)).toEqual([saved[0], { ...saved[2], before: ['Prologue'] }])
    expect(unrouted(left, files).map((f) => f.id)).toEqual([2, 3, 4, 6])
  })

  test('a route moves up and down one place', () => {
    expect(toRoutes(moveRoute(draft, ran, -1)).map((route) => route.name)).toEqual(['Prologue', 'Ran A', 'Nana A'])
    expect(toRoutes(moveRoute(draft, prologue, 1)).map((route) => route.name)).toEqual(['Nana A', 'Prologue', 'Ran A'])
  })

  test('the first route does not move up, nor the last one down', () => {
    expect(moveRoute(draft, prologue, -1)).toEqual(draft)
    expect(moveRoute(draft, ran, 1)).toEqual(draft)
  })

  test('Read first is ticked and unticked for one route only', () => {
    const ticked = setReadFirst(draft, prologue, nana, true)
    expect(toRoutes(ticked).map((route) => route.before)).toEqual([['Nana A'], ['Prologue'], ['Prologue', 'Nana A']])
    expect(toRoutes(setReadFirst(draft, ran, nana, false)).map((route) => route.before)).toEqual([[], ['Prologue'], ['Prologue']])
  })
})

describe('scripts', () => {
  test('a script moves up and down one place in its route', () => {
    expect(scriptsOf(moveScript(draft, nana, 3, -1), nana)).toEqual([3, 2, 4])
    expect(scriptsOf(moveScript(draft, nana, 3, 1), nana)).toEqual([2, 4, 3])
  })

  test('the first script does not move up, nor the last one down', () => {
    expect(moveScript(draft, nana, 2, -1)).toEqual(draft)
    expect(moveScript(draft, nana, 4, 1)).toEqual(draft)
  })

  test('scripts move to the end of another route in the order given', () => {
    const moved = moveScripts(draft, [2, 4], ran)
    expect(scriptsOf(moved, nana)).toEqual([3])
    expect(scriptsOf(moved, ran)).toEqual([5, 2, 4])
  })

  test('scripts in no route move into one', () => {
    expect(scriptsOf(moveScripts(draft, [6], prologue), prologue)).toEqual([1, 6])
  })

  test('scripts move out of every route', () => {
    const moved = moveScripts(draft, [2, 4], null)
    expect(scriptsOf(moved, nana)).toEqual([3])
    expect(unrouted(moved, files).map((f) => f.id)).toEqual([2, 4, 6])
  })
})

test('the scripts in no route come in natural name order', () => {
  const named = [file(1, 'a/0_10.ks'), file(2, 'a/0_2.ks'), file(3, 'a/0_1.ks'), file(4, 'a/0_3.ks')]
  const one = makeDraft([{ name: 'X', before: [], scripts: [4] }], named)
  expect(unrouted(one, named).map((f) => f.relative_path)).toEqual(['a/0_1.ks', 'a/0_2.ks', 'a/0_10.ks'])
})

test('no change touches the draft it was given', () => {
  const before = structuredClone(draft)
  addRoute(draft)
  renameRoute(draft, nana, 'X')
  deleteRoute(draft, prologue)
  moveRoute(draft, ran, -1)
  setReadFirst(draft, prologue, nana, true)
  moveScript(draft, nana, 3, 1)
  moveScripts(draft, [2], ran)
  unrouted(draft, files)
  expect(draft).toEqual(before)
})
