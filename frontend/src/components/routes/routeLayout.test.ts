import { EDITOR_SIZES, layOut, linePath, MAP_SIZES, type Point, type RouteLayout } from './routeLayout'
import { makeDraft, type DraftRoute } from './routesDraft'

const story = (...routes: [string, ...string[]][]): DraftRoute[] =>
  makeDraft(routes.map(([name, ...before]) => ({ name, before, scripts: [] })), [])

const DC5 = story(['Pro'], ['Com', 'Pro'], ...['Aft', 'Aik', 'Gep', 'Kak', 'Mna', 'Mzh', 'Ykn'].map((name): [string, string] => [name, 'Com']))
const ENDINGS = story(
  ['Prologue'], ['Common', 'Prologue'], ['A', 'Common'], ['A good', 'A'], ['A bad', 'A'], ['B', 'Common'], ['B good', 'B'],
  ['B bad', 'B'], ['Epilogue', 'A good', 'B good'], ['Side'],
)
const STORIES: Record<string, DraftRoute[]> = {
  'no routes': [],
  'one route': story(['Prologue']),
  'D.C.5': DC5,
  'endings and an epilogue': ENDINGS,
  'two routes in a row after a join': [...ENDINGS, ...story(['x'])].slice(0, -1).concat(
    { key: 20, name: 'After 1', before: [8], scripts: [] }, { key: 21, name: 'After 2', before: [20], scripts: [] },
    { key: 22, name: 'After 2b', before: [20], scripts: [] },
  ),
  'an arrow past a route': story(['A'], ['B', 'A'], ['C', 'B'], ['Side'], ['D', 'C', 'Side']),
  'an arrow past the only route below': story(['A'], ['B', 'A'], ['X'], ['Y', 'X'], ['Z', 'Y'], ['D', 'B', 'Z']),
  'a true route beside after stories': story(
    ['Common'], ['A', 'Common'], ['B', 'Common'], ['C', 'Common'], ['A after', 'A'], ['B after', 'B'], ['True', 'A', 'B', 'C'],
    ['Finale', 'A after', 'True'],
  ),
  'joins listed before what they join': story(['End', 'B', 'A'], ['B', 'Start'], ['A', 'Start'], ['Start']),
  'routes that depend on nothing among trees': story(
    ['S1'], ['A'], ['A1', 'A'], ['A2', 'A'], ['S2'], ['S3'], ['B'], ['B1', 'B'], ['B2', 'B'], ['S4'], ['End', 'S2', 'S4'],
  ),
  'two joins on one level': story(['A'], ['B'], ['C'], ['D'], ['A+D', 'A', 'D'], ['B+C', 'B', 'C'], ['All', 'A+D', 'B+C']),
}
const MODES = [
  { name: 'flowchart', avail: 640, isTree: false },
  { name: 'tree', avail: 320, isTree: true },
]

const SIZES = [{ of: 'editor', sizes: EDITOR_SIZES }, { of: 'map', sizes: MAP_SIZES }]

const cards = (layout: RouteLayout) => [...layout.cards].map(([key, [x, y]]) => ({ key, x, y }))
/** Whether the straight line between two points runs through a card, its border not counted. */
const crosses = (a: Point, b: Point, card: { x: number; y: number }, width: number, height: number) =>
  Math.max(a[0], b[0]) > card.x && Math.min(a[0], b[0]) < card.x + width
  && Math.max(a[1], b[1]) > card.y && Math.min(a[1], b[1]) < card.y + height

describe.each(SIZES.flatMap((size) => MODES.map((mode) => ({ ...mode, ...size }))))('$of $name', ({ avail, isTree, sizes }) => {
  describe.each(Object.entries(STORIES))('%s', (_, draft) => {
    const layout = layOut(draft, avail, isTree, sizes)

    test('every route, and Add route where there is one, have a place of their own inside the chart', () => {
      expect(layout.cards.size).toBe(draft.length)
      expect(layout.add === null).toBe(!sizes.hasAdd)
      const places = [...cards(layout), ...(layout.add ? [{ key: -1, x: layout.add[0], y: layout.add[1] }] : [])]
      for (const place of places) {
        expect(place.x, String(place.key)).toBeGreaterThanOrEqual(0)
        expect(place.x + layout.cardWidth).toBeLessThanOrEqual(layout.width)
        expect(place.y).toBeGreaterThanOrEqual(0)
        expect(place.y + sizes.cardHeight).toBeLessThanOrEqual(layout.height)
        for (const other of places) {
          if (other === place) continue
          expect(Math.abs(place.x - other.x) >= layout.cardWidth || Math.abs(place.y - other.y) >= sizes.cardHeight, `${place.key} on ${other.key}`).toBe(true)
        }
      }
    })

    test('every arrow goes from the end of one route to the start of the next, and past the others', () => {
      expect(layout.lines).toHaveLength(draft.reduce((sum, route) => sum + route.before.length, 0))
      for (const { from, to, points } of layout.lines) {
        for (let i = 1; i < points.length; i++) {
          const [a, b] = [points[i - 1], points[i]]
          expect(a[0] === b[0] || a[1] === b[1], 'only straight lines and right angles').toBe(true)
          for (const card of cards(layout)) {
            expect(crosses(a, b, card, layout.cardWidth, sizes.cardHeight), `${from} to ${to} through ${card.key}`).toBe(false)
          }
        }
        for (const [x] of points) expect(x, 'an arrow stays inside the chart').toBeLessThanOrEqual(layout.width)
        expect(layout.cards.get(to)![1], 'the arrow points down').toBeGreaterThan(layout.cards.get(from)![1])
      }
    })
  })
})

test.each(MODES)('without Add route the $name ends at its last card and its rightmost card or arrow', ({ avail, isTree }) => {
  for (const [name, draft] of Object.entries(STORIES)) {
    const layout = layOut(draft, avail, isTree, MAP_SIZES)
    const bottom = Math.max(0, ...cards(layout).map((card) => card.y + MAP_SIZES.cardHeight))
    const right = Math.max(0, ...cards(layout).map((card) => card.x + layout.cardWidth), ...layout.lines.flatMap((line) => line.points.map(([x]) => x)))
    expect(layout.height, name).toBe(bottom)
    expect(layout.width, name).toBe(right)
  }
})

test('the map has wider cards, closer rows and no room for a plus', () => {
  const layout = layOut(story(['A'], ['B', 'A']), 1200, false, MAP_SIZES)
  expect(layout).toMatchObject({ cardWidth: 184, width: 184, height: 66 + 28 + 66 })
})

test('the branches of D.C.5 fit beside the panel at 1280 px and at 1440 px, the common route over their middle', () => {
  for (const avail of [636, 796]) {
    const layout = layOut(DC5, avail, false)
    expect(layout.width).toBeLessThanOrEqual(avail)
    expect(layout.cards.get(1)![0]).toBe(layout.cards.get(5)![0])
  }
})

test('a route that depends on nothing stands beside the first ones, where the branches leave room', () => {
  const side = { key: 20, name: 'Side', before: [], scripts: [] }
  for (const draft of [[...DC5, side], [side, ...DC5]]) {
    const layout = layOut(draft, 636, false)
    expect(layout.width).toBeLessThanOrEqual(636)
    expect(layout.cards.get(20)![1]).toBe(0)
  }
})

test('a card is never wider than it needs to be, nor too narrow to read', () => {
  expect(layOut(story(['Prologue']), 1200, false).cardWidth).toBe(168)
  expect(layOut(DC5, 300, false).cardWidth).toBe(80)
  expect(layOut(DC5, 300, false, MAP_SIZES).cardWidth, 'room for the number of lines').toBe(96)
})

test('routes that join never share a line with the branches beside them', () => {
  const layout = layOut(STORIES['a true route beside after stories'], 1000, false)
  const levels = (to: number) => new Set(layout.lines.filter((line) => line.to === to).flatMap(({ points }) => points.slice(1, -1).map(([, y]) => y)))
  expect([...levels(6)].some((y) => levels(4).has(y) || levels(5).has(y))).toBe(false)
})

test('a line is drawn with round corners', () => {
  expect(linePath([[10, 0], [10, 20], [50, 20], [50, 40]])).toBe('M10 0L10 14Q10 20 16 20L44 20Q50 20 50 26L50 40')
  expect(linePath([[10, 0], [10, 40]])).toBe('M10 0L10 40')
  expect(linePath([[10, 0], [10, 20], [14, 20], [14, 40]])).toBe('M10 0L10 18Q10 20 12 20L12 20Q14 20 14 22L14 40')
})
