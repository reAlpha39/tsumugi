import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import type { OverviewFile } from '../../types'
import { makeDraft } from '../routes/routesDraft'
import { RouteMap } from './RouteMap'

const size = vi.hoisted(() => ({ width: 900 }))
vi.mock('../routes/useWidth', () => ({ useWidth: () => [() => {}, size.width] }))

const file = (id: number, lines: number, done = 0, triage = 0): OverviewFile => ({ id, path: `s${id}.ks`, lines, done, drafted: 0, triage })
const FILES = new Map([file(1, 60, 60), file(2, 90, 85, 4), file(3, 1200, 200), file(4, 1), file(5, 0)].map((f) => [f.id, f]))
const draft = makeDraft(
  [
    { name: 'Akari', before: ['Common'], scripts: [2] },
    { name: 'Mio', before: ['Common'], scripts: [3] },
    { name: 'Common', before: [], scripts: [1] },
    { name: 'Akari end', before: ['Akari'], scripts: [4] },
    { name: 'Not written', before: ['Mio'], scripts: [] },
    { name: 'Empty scripts', before: ['Mio'], scripts: [5] },
  ],
  [...FILES.values()],
)

type Props = Partial<Parameters<typeof RouteMap>[0]>
const map = (props: Props, onPick: (name: string | null) => void) => (
  <MemoryRouter>
    <RouteMap slug="s" draft={draft} files={FILES} restCount={3} picked={null} onPick={onPick} {...props} />
  </MemoryRouter>
)
function show(props: Props = {}) {
  const onPick = vi.fn()
  const view = render(map(props, onPick))
  return { onPick, ...view, update: (next: Props) => view.rerender(map(next, onPick)) }
}
const card = (name: RegExp) => screen.getByRole('button', { name })
const names = () => screen.getAllByRole('listitem').map((item) => within(item).getByRole('button').firstElementChild!.firstElementChild!.textContent)

beforeEach(() => { size.width = 900 })
afterEach(() => {
  vi.restoreAllMocks()
  delete (HTMLElement.prototype as Partial<HTMLElement>).scrollIntoView
})

test('a card has its route, its Triage number, its lines and a tooltip', () => {
  show({ picked: 'Akari' })
  expect(card(/^Akari\s*4/)).toHaveAttribute('aria-pressed', 'true')
  expect(card(/^Akari\s*4/)).toHaveAttribute('title', '85 of 90 lines done')
  expect(card(/^Akari\s*4/)).toHaveTextContent(/^Akari\s*4 in Triage\s*90 lines$/)
  expect(screen.getByTitle('4 in Triage')).toHaveTextContent('4')
  expect(screen.getByTitle('Akari')).toHaveTextContent('Akari') // a cut name can be read in full
  expect(card(/^Mio/)).toHaveTextContent(/^Mio\s*1,200 lines$/) // nothing in Triage
  expect(card(/^Mio/)).toHaveAttribute('title', '200 of 1,200 lines done')
  expect(card(/^Mio/)).toHaveAttribute('aria-pressed', 'false')
  expect(card(/^Akari end/)).toHaveTextContent(/^Akari end\s*1 line$/)
})

test.each(['Not written', 'Empty scripts'])('a route without lines shows its name alone: %s', (name) => {
  show()
  const button = card(new RegExp(`^${name}`))
  expect(button.textContent).toBe(name)
  expect(button).not.toHaveAttribute('title')
  expect(button.children).toHaveLength(1) // no bar
})

test('cards stand in story order, and a click picks one', async () => {
  const { onPick } = show()
  expect(names()).toEqual(['Common', 'Akari', 'Akari end', 'Mio', 'Not written', 'Empty scripts'])
  await userEvent.click(card(/^Mio/))
  expect(onPick).toHaveBeenLastCalledWith('Mio')
})

test('the routes read before the picked one are outlined, and their arrows marked', () => {
  const { container } = show({ picked: 'Akari end' })
  for (const name of [/^Common/, /^Akari\s*4/]) expect(card(name)).toHaveClass('border-indigo', 'border')
  expect(card(/^Mio/)).toHaveClass('border-rule')
  expect(card(/^Akari end/)).toHaveClass('border-2', 'border-indigo')
  expect(container.querySelectorAll('path[marker-end].stroke-indigo')).toHaveLength(2)
  expect(screen.getByRole('region', { name: 'Routes' })).toContainElement(screen.getByRole('region', { name: 'Route map' }))
})

test.each([[3, '3 scripts not in a route'], [1, '1 script not in a route']])('the scripts in no route can be picked: %i', async (restCount, text) => {
  const { onPick, update } = show({ restCount, picked: 'Mio' })
  const button = screen.getByRole('button', { name: text })
  expect(button).toHaveAttribute('aria-pressed', 'false')
  await userEvent.click(button)
  expect(onPick).toHaveBeenLastCalledWith(null)
  update({ restCount, picked: null })
  expect(button).toHaveAttribute('aria-pressed', 'true')
})

test('without scripts outside the routes there is no button for them; Edit opens Routes', () => {
  show({ restCount: 0 })
  expect(screen.queryByRole('button', { name: /not in a route/ })).toBeNull()
  expect(screen.getByRole('link', { name: 'Edit' })).toHaveAttribute('href', '/p/s/reference?tab=routes')
})

test('the chart leaves room for the padding and a scrollbar that takes width', () => {
  size.width = 600 // a flowchart whose columns fill the width they are given
  show()
  const chart = screen.getByRole('region', { name: 'Route map' }).firstElementChild as HTMLElement
  expect(parseFloat(chart.style.width)).toBeLessThanOrEqual(600 - 2 * 20 - 12)
})

test('under 560 px of width it is the list with one route a row', () => {
  const tops = () => new Set(screen.getAllByRole('listitem').map((item) => item.style.top)).size
  const wide = show()
  expect(tops()).toBeLessThan(draft.length)
  wide.unmount()
  size.width = 559
  show()
  expect(tops()).toBe(draft.length)
})

/** A view 200 px high and wide onto the chart; jsdom lays nothing out. */
function fakeLayout() {
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
    const region = this.closest<HTMLElement>('[aria-label="Route map"]')!
    if (this === region) return new DOMRect(0, 0, 200, 200)
    return new DOMRect(parseFloat(this.style.left) - region.scrollLeft, parseFloat(this.style.top) - region.scrollTop, parseFloat(this.style.width), parseFloat(this.style.height))
  })
}
const mapRegion = () => screen.getByRole('region', { name: 'Route map' })

test('the picked card is brought into view inside the map, without moving the page', () => {
  fakeLayout()
  const scrollPage = vi.fn()
  HTMLElement.prototype.scrollIntoView = scrollPage
  size.width = 400 // the list: Empty scripts is its last row, Common its first
  const { update } = show({ picked: 'Empty scripts' })
  const down = mapRegion().scrollTop
  expect(down).toBeGreaterThan(0)
  update({ picked: 'Common' })
  expect(mapRegion().scrollTop).toBeLessThan(down)
  expect(scrollPage).not.toHaveBeenCalled()
})

test('a picked card off to the side is brought into view sideways too', () => {
  fakeLayout() // 900 px of chart behind a view 200 px wide
  const { update } = show({ picked: 'Common' })
  const across = mapRegion().scrollLeft
  update({ picked: 'Mio' }) // the right-hand card of its row
  expect(mapRegion().scrollLeft).toBeGreaterThan(across)
})

test('a live read with the same content leaves a map scrolled by hand where it is; a card that moved is shown again', () => {
  fakeLayout()
  size.width = 400
  const { update } = show({ picked: 'Empty scripts' })
  mapRegion().scrollTop = 0
  update({ picked: 'Empty scripts', draft: draft.map((route) => ({ ...route })), files: new Map(FILES) })
  expect(mapRegion().scrollTop).toBe(0)
  update({ picked: 'Empty scripts', draft: draft.filter((route) => route.name !== 'Akari end') })
  expect(mapRegion().scrollTop).toBeGreaterThan(0)
})

test('before the width is known nothing is scrolled: that layout is not the one shown', () => {
  fakeLayout()
  size.width = 0
  show({ picked: 'Empty scripts' })
  expect(mapRegion().scrollTop).toBe(0)
})

test('the map is marked as one that may scroll sideways, for the layout sweep', () => {
  show()
  expect(screen.getByRole('region', { name: 'Route map' })).toHaveAttribute('data-layout-scroll')
})
