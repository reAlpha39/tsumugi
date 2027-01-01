import { nearest, storyOrder, type DraftRoute } from './routesDraft'

export type Point = [x: number, y: number]

/** Where everything in the chart stands, in pixels from its top left corner. */
export interface RouteLayout {
  width: number
  height: number
  cardWidth: number
  /** The top left corner of each route's card, by key, in story order. */
  cards: Map<number, Point>
  /** One arrow for each route read first, drawn in straight lines and right angles. */
  lines: { from: number; to: number; points: Point[] }[]
  /** The top left corner of the "Add route" card; null when the chart has none. */
  add: Point | null
}

export interface ChartSizes {
  cardHeight: number
  minCard: number
  maxCard: number
  rowGap: number
  /** An "Add route" card, and room for the plus that the selected card has. */
  hasAdd: boolean
}

export const EDITOR_SIZES: ChartSizes = { cardHeight: 48, minCard: 80, maxCard: 168, rowGap: 38, hasAdd: true }
/** A card of the map also shows its number of lines: "10,446 lines" has to fit. */
export const MAP_SIZES: ChartSizes = { cardHeight: 66, minCard: 96, maxCard: 184, rowGap: 28, hasAdd: false }

/** The selected one's border is a pixel wider, so a card gives it a pixel less padding. */
export const CARD_LOOK = {
  selected: 'border-2 border-indigo bg-indigo-tint',
  earlier: 'border border-indigo bg-paper',
  other: 'border border-rule bg-paper hover:border-indigo-line',
}

const COLUMN_GAP = 10
/** Between two lines that run side by side. */
const TRACK = 8
/** An arrow's line ends this much before the card: its head fills the rest. */
const HEAD = 5
/** The plus of the selected card stands out this much to the right. */
const PLUS = 12

const TREE_CARD = 200
const TREE_GAP = 10
const TREE_INDENT = 22

type NeedsOf = (route: DraftRoute) => number[]

/** A place in a row of the chart: a route, or the room an arrow needs to pass that row. */
interface Slot {
  level: number
  parents: Slot[]
  /** The slots below that hang on this one alone. */
  children: Slot[]
  /** The column within its own tree, then in the chart. */
  own: number
  column: number
}

/** The routes in rows, each below all it reads first. */
function flowchart(order: DraftRoute[], needsOf: NeedsOf, avail: number, { cardHeight, minCard, maxCard, rowGap, hasAdd }: ChartSizes): RouteLayout {
  const rows: Slot[][] = []
  const slots = new Map<number, Slot>()
  const passing = new Map<string, Slot>()

  const place = (level: number, parents: Slot[]): Slot => {
    const slot: Slot = { level, parents, children: [], own: 0, column: 0 }
    if (parents.length === 1) parents[0].children.push(slot)
    ;(rows[level] ??= []).push(slot)
    return slot
  }
  /** Where an arrow from the route `key` stands in the row `level`: at its card, or in room kept free further down. */
  const reach = (key: number, level: number): Slot => {
    const slot = slots.get(key)!
    if (slot.level === level) return slot
    const id = `${key} in ${level}`
    const room = passing.get(id) ?? place(level, [reach(key, level - 1)])
    passing.set(id, room)
    return room
  }
  for (const route of order) {
    const needs = needsOf(route)
    const level = Math.max(-1, ...needs.map((key) => slots.get(key)!.level)) + 1
    slots.set(route.key, place(level, needs.map((key) => reach(key, level - 1))))
  }

  let free = 0
  const pack = (slot: Slot) => {
    slot.children.forEach(pack)
    const [first, last] = [slot.children[0], slot.children.at(-1)]
    slot.own = first && last ? (first.own + last.own) / 2 : free++
  }
  const [roots = [], ...below] = rows
  roots.filter((slot) => slot.children.length > 0).forEach(pack)
  // One with nothing under it needs no column to itself: it stands beside the root before it.
  roots.forEach((slot, i) => { if (slot.children.length === 0) slot.own = i > 0 ? roots[i - 1].own + 1 : 0 })
  below.flat().filter((slot) => slot.parents.length > 1).forEach(pack)
  for (const row of rows) {
    for (const slot of row) {
      const [parent] = slot.parents
      if (slot.parents.length > 1) slot.column = slot.parents.reduce((sum, { column }) => sum + column, 0) / slot.parents.length
      else slot.column = parent ? parent.column + slot.own - parent.own : slot.own
    }
    row.sort((a, b) => a.column - b.column)
    row.forEach((slot, i) => { if (i > 0) slot.column = Math.max(slot.column, row[i - 1].column + 1) })
  }

  const addColumn = (rows[0]?.at(-1)?.column ?? -1) + 1
  const columns = [...(hasAdd ? [addColumn] : []), ...rows.flat().map((slot) => slot.column)]
  const first = Math.min(0, ...columns)
  const count = Math.max(0, ...columns) - first + 1
  const plus = hasAdd ? PLUS : 0
  const fits = Math.floor((avail - plus - COLUMN_GAP * (count - 1)) / count)
  const cardWidth = Math.max(minCard, Math.min(maxCard, fits))
  // The small addition keeps two equal columns equal when one of them was reached through a sum of fractions.
  const left = (column: number) => Math.round((column - first) * (cardWidth + COLUMN_GAP) + 1e-6)

  // Branches share a line above their row. A route that joins several gets a line of its own, or it would look like a branch.
  const tops: number[] = []
  const trackOf = new Map<Slot, number>()
  rows.forEach((row, level) => {
    const branches = row.some((slot) => slot.parents.length === 1) ? 1 : 0
    const joins = row.filter((slot) => slot.parents.length > 1)
    joins.forEach((slot, i) => trackOf.set(slot, branches + i))
    const extra = Math.max(0, branches + joins.length - 1) * TRACK
    tops.push(level === 0 ? 0 : tops[level - 1] + cardHeight + rowGap + extra)
  })
  const middle = (slot: Slot) => left(slot.column) + cardWidth / 2

  const lines = order.flatMap((route) => needsOf(route).map((from) => {
    const start = slots.get(from)!
    const end = slots.get(route.key)!
    const points: Point[] = [[middle(start), tops[start.level] + cardHeight]]
    for (let level = start.level + 1; level <= end.level; level++) {
      const [x] = points[points.length - 1]
      const slot = level === end.level ? end : reach(from, level)
      const y = tops[level] - rowGap / 2 - (trackOf.get(slot) ?? 0) * TRACK
      if (middle(slot) !== x) points.push([x, y], [middle(slot), y])
    }
    points.push([middle(end), tops[end.level] - HEAD])
    return { from, to: route.key, points }
  }))

  const cards = new Map<number, Point>(order.map(({ key }) => [key, [left(slots.get(key)!.column), tops[slots.get(key)!.level]]]))
  // Without "Add route" nothing stands right of the last card or arrow: an arrow's room there is not kept whole.
  const rightmost = () => Math.max(0, ...[...cards.values()].map(([x]) => x + cardWidth), ...lines.flatMap(({ points }) => points.map(([x]) => x)))

  return {
    width: hasAdd ? left(first + count - 1) + cardWidth + plus : rightmost(),
    height: order.length === 0 && !hasAdd ? 0 : (tops.at(-1) ?? 0) + cardHeight + plus,
    cardWidth,
    cards,
    lines,
    add: hasAdd ? [left(addColumn), 0] : null,
  }
}

/** One route a row, set in under what it reads first: for a narrow screen. */
function tree(order: DraftRoute[], needsOf: NeedsOf, avail: number, { cardHeight, minCard, hasAdd }: ChartSizes): RouteLayout {
  const levels = new Map<number, number>()
  for (const route of order) levels.set(route.key, Math.max(-1, ...needsOf(route).map((key) => levels.get(key)!)) + 1)
  const deepest = Math.max(0, ...levels.values()) * TREE_INDENT
  const joins = order.filter((route) => needsOf(route).length > 1)
  // Between the cards and the first arrow that goes round them; it has the plus in it.
  const gap = hasAdd ? PLUS : TRACK
  const margin = joins.length > 0 ? gap + (joins.length - (hasAdd ? 0 : 1)) * TRACK : hasAdd ? PLUS : 0
  const cardWidth = Math.max(minCard, Math.min(TREE_CARD, avail - deepest - margin))
  const right = deepest + cardWidth
  const row = cardHeight + TREE_GAP
  const cards = new Map<number, Point>(order.map(({ key }, i) => [key, [levels.get(key)! * TREE_INDENT, i * row]]))

  const lines = order.flatMap((route) => {
    // The nearest one above has only its own branches in between, so a line down its left side is free.
    // The others go round the cards on the right.
    const needs = needsOf(route).toSorted((a, b) => cards.get(b)![1] - cards.get(a)![1])
    const [toX, toY] = cards.get(route.key)!
    const y = toY + cardHeight / 2
    return needs.map((from, i) => {
      const [x, top] = cards.get(from)!
      const down = x + TREE_INDENT / 2
      const round = right + gap + joins.indexOf(route) * TRACK
      const points: Point[] = i === 0
        ? [[down, top + cardHeight], [down, y], [toX - HEAD, y]]
        : [[x + cardWidth, top + cardHeight / 2], [round, top + cardHeight / 2], [round, y], [toX + cardWidth + HEAD, y]]
      return { from, to: route.key, points }
    })
  })
  const last = order.length * row
  const height = hasAdd ? last + cardHeight : Math.max(0, last - TREE_GAP)
  const width = order.length === 0 && !hasAdd ? 0 : right + margin
  return { width, height, cardWidth, cards, lines, add: hasAdd ? [0, last] : null }
}

/** Places the routes in a chart `avail` pixels wide; with too many side by side it gets wider. */
export function layOut(draft: DraftRoute[], avail: number, isTree: boolean, sizes: ChartSizes = EDITOR_SIZES): RouteLayout {
  const order = storyOrder(draft)
  const needs = new Map(order.map(({ key }) => [key, nearest(draft, key)]))
  return (isTree ? tree : flowchart)(order, ({ key }) => needs.get(key)!, avail, sizes)
}

const CORNER = 6

/** The points as an SVG path with round corners. */
export function linePath(points: Point[]): string {
  const towards = ([x, y]: Point, [toX, toY]: Point, by: number): Point => [x + Math.sign(toX - x) * by, y + Math.sign(toY - y) * by]
  const length = (a: Point, b: Point) => Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1])
  const corners = points.slice(1, -1).map((point, i) => {
    const [before, after] = [points[i], points[i + 2]]
    const radius = Math.min(CORNER, length(before, point) / 2, length(point, after) / 2)
    return `L${towards(point, before, radius).join(' ')}Q${point.join(' ')} ${towards(point, after, radius).join(' ')}`
  })
  return `M${points[0].join(' ')}${corners.join('')}L${points[points.length - 1].join(' ')}`
}
