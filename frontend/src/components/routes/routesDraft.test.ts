import type { FileOut, StoryRoute } from '../../types'
import {
  above, addRoute, deleteRoute, makeDraft, moveScript, moveScripts, nearest, renameRoute, setReadFirst, storyOrder, toRoutes,
  unrouted,
} from './routesDraft'

const file = (id: number, relative_path = `s_${id}.ks`): FileOut => ({ id, relative_path, lines: 10, by_status: {}, triage: 0 })
const files = [1, 2, 3, 4, 5, 6].map((id) => file(id))

const saved: StoryRoute[] = [
  { name: 'Prologue', before: [], scripts: [1] },
  { name: 'Nana A', before: ['Prologue'], scripts: [2, 3, 4] },
  { name: 'Ran A', before: ['Nana A'], scripts: [5] },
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
    expect(draft[1].before).toEqual([prologue])
  })

  test('a script the project no longer has is left out', () => {
    const gone = makeDraft([{ name: 'Nana A', before: [], scripts: [2, 99, 3] }], files)
    expect(toRoutes(gone)).toEqual([{ name: 'Nana A', before: [], scripts: [2, 3] }])
  })

  test('the keys of the draft before it can be kept', () => {
    const kept = makeDraft(saved, files, [7, 3, 5])
    expect(kept.map((route) => route.key)).toEqual([7, 3, 5])
    expect(kept[2].before).toEqual([3])
    expect(toRoutes(kept)).toEqual(saved)
  })

  test('Read first is written in list order, whatever order it was ticked in', () => {
    const both = setReadFirst(setReadFirst(addRoute(draft, null), 3, ran, true), 3, prologue, true)
    const swapped = setReadFirst(setReadFirst(deleteRoute(both, nana), 3, prologue, false), 3, prologue, true)
    expect(toRoutes(setReadFirst(swapped, ran, prologue, false)).at(-1)?.before).toEqual(['Prologue', 'Ran A'])
  })

  test('a route that another one brings along is not written', () => {
    const flat = makeDraft([...saved.slice(0, 2), { ...saved[2], before: ['Prologue', 'Nana A'] }], files)
    expect(toRoutes(flat)).toEqual(saved)
  })
})

describe('routes', () => {
  test('a new route is empty, stands last in the list and has a key of its own', () => {
    const added = addRoute(draft, null)
    expect(added.slice(0, 3)).toEqual(draft)
    expect(added[3]).toMatchObject({ name: '', before: [], scripts: [] })
    expect([prologue, nana, ran]).not.toContain(added[3].key)
    expect(addRoute([], null)).toHaveLength(1)
  })

  test('a route added after another reads that one first', () => {
    expect(addRoute(draft, nana)[3].before).toEqual([nana])
  })

  test('a renamed route is still read first by the others', () => {
    expect(toRoutes(renameRoute(draft, prologue, 'Opening')).map((route) => [route.name, route.before])).toEqual([
      ['Opening', []],
      ['Nana A', ['Opening']],
      ['Ran A', ['Nana A']],
    ])
  })

  test('the routes after a deleted one are joined to what it read first, and its scripts are in no route', () => {
    const left = deleteRoute(draft, nana)
    expect(toRoutes(left)).toEqual([saved[0], { ...saved[2], before: ['Prologue'] }])
    expect(unrouted(left, files).map((f) => f.id)).toEqual([2, 3, 4, 6])
    expect(toRoutes(deleteRoute(draft, prologue)).map((route) => route.before)).toEqual([[], ['Nana A']])
  })
})

describe('Read first', () => {
  test('a route brings along what it reads first itself', () => {
    expect(above(draft, ran)).toEqual(new Set([prologue, nana]))
    expect(above(draft, prologue)).toEqual(new Set())
    expect(nearest(draft, ran)).toEqual([nana])
  })

  test('it is ticked and unticked for one route only', () => {
    const [side] = addRoute(draft, null).slice(-1)
    const ticked = setReadFirst([...draft, side], nana, side.key, true)
    expect(nearest(ticked, nana)).toEqual([prologue, side.key])
    expect(nearest(ticked, ran)).toEqual([nana])
    expect(nearest(setReadFirst(ticked, nana, prologue, false), nana)).toEqual([side.key])
  })

  test('a tick that made another one needless gives it back when it is taken away', () => {
    const both = setReadFirst(setReadFirst(addRoute(draft, prologue), 3, nana, true), 3, ran, true)
    expect(nearest(both, 3)).toEqual([ran])
    expect(nearest(setReadFirst(both, 3, ran, false), 3)).toEqual([nana])
  })

  test('routes that wait for each other do not hang the page', () => {
    const circle = setReadFirst(draft, prologue, ran, true)
    expect(above(circle, prologue)).toEqual(new Set([prologue, nana, ran]))
    expect(storyOrder(circle).map((route) => route.key)).toEqual([])
  })
})

describe('storyOrder', () => {
  const order = (...routes: [string, string[]][]) =>
    storyOrder(makeDraft(routes.map(([name, before]) => ({ name, before, scripts: [] })), [])).map((route) => route.name)

  test('it goes down one branch to its end, then the next, whatever order the list has', () => {
    expect(order(['Epilogue', ['B', 'A end']], ['Prologue', []], ['A', ['Prologue']], ['B', ['Prologue']], ['A end', ['A']]))
      .toEqual(['Prologue', 'A', 'A end', 'B', 'Epilogue'])
  })

  test('a route that depends on nothing keeps its place among the others like it', () => {
    expect(order(['Side', []], ['Prologue', []], ['A', ['Prologue']])).toEqual(['Side', 'Prologue', 'A'])
  })
})

describe('scripts', () => {
  test('a script moves to another place in its route', () => {
    expect(scriptsOf(moveScript(draft, nana, 3, 0), nana)).toEqual([3, 2, 4])
    expect(scriptsOf(moveScript(draft, nana, 2, 2), nana)).toEqual([3, 4, 2])
    expect(scriptsOf(moveScript(draft, nana, 4, 0), nana)).toEqual([4, 2, 3])
  })

  test('a place outside the route changes nothing', () => {
    expect(moveScript(draft, nana, 2, -1)).toEqual(draft)
    expect(moveScript(draft, nana, 4, 3)).toEqual(draft)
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
  addRoute(draft, nana)
  renameRoute(draft, nana, 'X')
  deleteRoute(draft, prologue)
  setReadFirst(draft, ran, prologue, true)
  storyOrder(draft)
  nearest(draft, ran)
  moveScript(draft, nana, 3, 2)
  moveScripts(draft, [2], ran)
  unrouted(draft, files)
  expect(draft).toEqual(before)
})
